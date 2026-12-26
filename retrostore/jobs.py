"""Download manager + install queue.

One background worker (configurable) processes jobs sequentially:

    queued -> downloading -> verifying -> transferring -> installing -> completed
                                                                   \\-> transferred
    any active state -> cancelled (cooperative cancel flag)
    any failure -> failed (with a French error message and stable code)
"""

from __future__ import annotations

import logging
import os
import threading
import time
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

import httpx

from .config import Settings
from .db import SQLiteCache
from .devices.base import DeviceError
from .devices.manager import DeviceManager
from .errors import DownloadError, IncompatibleIpaError, JobCancelledError
from .ipa import IpaFormatError, IpaInspection, inspect_ipa
from .models import (
    ACTIVE_JOB_STATUSES,
    TERMINAL_JOB_STATUSES,
    AppRecord,
    InstallResult,
    Job,
    JobStatus,
)
from .providers.base import ProviderError
from .providers.registry import ProviderRegistry
from .util import (
    USER_AGENT,
    cache_key_for,
    media_cache_name,
    safe_remote_filename,
    utc_now_iso,
)

logger = logging.getLogger("retrostore.jobs")

MAX_JOBS_IN_MEMORY = 200
MAX_JOBS_IN_DB = 150


class JobManager:
    def __init__(
        self,
        settings: Settings,
        cache: SQLiteCache,
        registry: ProviderRegistry,
        device_manager: DeviceManager,
        *,
        http_transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.settings = settings
        self.cache = cache
        self.registry = registry
        self.device_manager = device_manager
        self._http_transport = http_transport
        self._lock = threading.RLock()
        self._jobs: dict[str, Job] = {}
        self._events: dict[str, threading.Event] = {}
        self._futures: dict[str, Future] = {}
        self._executor = ThreadPoolExecutor(max_workers=settings.job_workers, thread_name_prefix="retrostore-job")
        self._shutting_down = False
        self.settings.ensure_dirs()
        self._load_existing()

    # -- persistence / recovery --------------------------------------------

    def _load_existing(self) -> None:
        for raw in reversed(self.cache.list_jobs(MAX_JOBS_IN_DB)):
            try:
                job = Job.model_validate(raw)
            except Exception:
                continue
            if job.status in ACTIVE_JOB_STATUSES:
                job.status = "failed"
                job.error = "Le serveur a été redémarré : cette tâche a été interrompue. Relance l'installation."
                job.error_code = "server_restarted"
                job.message = "Interrompu par le redémarrage du serveur"
                job.finished_at = utc_now_iso()
                job.updated_at = job.finished_at
                self.cache.save_job(job.job_id, job.model_dump(mode="json"))
            self._jobs[job.job_id] = job

    def _save(self, job: Job) -> None:
        self.cache.save_job(job.job_id, job.model_dump(mode="json"))

    def _update(self, job_id: str, **changes) -> Job | None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            for key, value in changes.items():
                setattr(job, key, value)
            if "progress" in changes and job.progress is not None:
                job.progress = max(0, min(100, int(job.progress)))
            if job.status in TERMINAL_JOB_STATUSES and not job.finished_at:
                job.finished_at = utc_now_iso()
            job.updated_at = utc_now_iso()
            self._save(job)
            return job.model_copy(deep=True)

    def _prune(self) -> None:
        with self._lock:
            finished = sorted(
                (j for j in self._jobs.values() if j.status in TERMINAL_JOB_STATUSES),
                key=lambda j: j.updated_at,
                reverse=True,
            )
            for stale in finished[MAX_JOBS_IN_MEMORY:]:
                self._jobs.pop(stale.job_id, None)
            self.cache.prune_jobs(MAX_JOBS_IN_DB)

    # -- public API ---------------------------------------------------------

    def list_jobs(self, limit: int = 100) -> list[Job]:
        with self._lock:
            jobs = sorted(self._jobs.values(), key=lambda j: j.created_at, reverse=True)
            return [j.model_copy(deep=True) for j in jobs[: max(1, limit)]]

    def get_job(self, job_id: str) -> Job | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return job.model_copy(deep=True) if job is not None else None

    def active_count(self) -> int:
        with self._lock:
            return sum(1 for j in self._jobs.values() if j.status in ACTIVE_JOB_STATUSES)

    def find_active(self, provider: str, app_id: str) -> Job | None:
        with self._lock:
            for job in sorted(self._jobs.values(), key=lambda j: j.created_at, reverse=True):
                if job.provider == provider and job.app_id == app_id and job.status in ACTIVE_JOB_STATUSES:
                    return job.model_copy(deep=True)
        return None

    def submit(self, record: AppRecord) -> tuple[Job, bool]:
        """Queue an install. Returns (job, deduplicated)."""
        if record.compatible is False:
            raise IncompatibleIpaError(
                f"« {record.title} » n'est pas compatible avec iOS {self.settings.target_ios} 32 bits : "
                f"{record.compatibility_note or 'architecture ou version iOS incompatible'}."
            )
        with self._lock:
            if self._shutting_down:
                raise RuntimeError("Le gestionnaire de tâches est en cours d'arrêt.")
            existing = self.find_active(record.provider, record.id)
            if existing is not None:
                return existing, True
            now = utc_now_iso()
            job_id = uuid.uuid4().hex[:12]
            job = Job(
                job_id=job_id,
                provider=record.provider,
                app_id=record.id,
                app_title=record.title,
                app_version=record.version,
                app_icon_url=record.icon_url,
                status="queued",
                progress=0,
                message="En attente dans la file d'installation…",
                created_at=now,
                updated_at=now,
            )
            self._jobs[job_id] = job
            self._save(job)
            event = threading.Event()
            self._events[job_id] = event
            self._futures[job_id] = self._executor.submit(self._run_job, job_id, record, event)
            return job.model_copy(deep=True), False

    def cancel(self, job_id: str) -> tuple[Job | None, bool]:
        """Request cancellation. Returns (job, cancel_requested_now)."""
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None, False
            if job.status in TERMINAL_JOB_STATUSES or job.cancel_requested:
                return job.model_copy(deep=True), False
            job.cancel_requested = True
            event = self._events.get(job_id)
            future = self._futures.get(job_id)
            if future is not None and future.cancel():
                # Was still queued and never started: finish immediately.
                self._events.pop(job_id, None)
                self._futures.pop(job_id, None)
                for key, value in {
                    "status": "cancelled",
                    "message": "Tâche annulée avant démarrage.",
                    "finished_at": utc_now_iso(),
                    "updated_at": utc_now_iso(),
                }.items():
                    setattr(job, key, value)
                self._save(job)
                return job.model_copy(deep=True), True
            job.message = "Annulation demandée…"
            job.updated_at = utc_now_iso()
            self._save(job)
            if event is not None:
                event.set()
            return job.model_copy(deep=True), True

    def shutdown(self) -> None:
        with self._lock:
            self._shutting_down = True
            for job_id, future in list(self._futures.items()):
                job = self._jobs.get(job_id)
                if future.cancel() and job is not None and job.status in ACTIVE_JOB_STATUSES:
                    job.status = "cancelled"
                    job.cancel_requested = True
                    job.message = "Tâche annulée avant démarrage."
                    job.finished_at = utc_now_iso()
                    job.updated_at = job.finished_at
                    self._save(job)
                    self._events.pop(job_id, None)
                    self._futures.pop(job_id, None)
                else:
                    event = self._events.get(job_id)
                    if event is not None:
                        event.set()
        self._executor.shutdown(wait=True, cancel_futures=True)

    # -- worker -------------------------------------------------------------

    def _run_job(self, job_id: str, record: AppRecord, cancel_event: threading.Event) -> None:
        try:
            with self._lock:
                job = self._jobs.get(job_id)
                if job is None:
                    return
                if cancel_event.is_set() or job.cancel_requested:
                    raise JobCancelledError()
            self._update(
                job_id,
                status="downloading",
                started_at=utc_now_iso(),
                progress=1,
                message="Préparation du téléchargement…",
            )
            target, inspection, cache_hit = self._obtain_package(job_id, record, cancel_event)
            self._store_icon(record, inspection)

            summary = inspection.to_summary(self.settings.target_ios, file_size=target.stat().st_size)
            self._update(
                job_id,
                inspection=summary,
                file_size=summary.file_size,
                cache_hit=cache_hit,
            )
            if cancel_event.is_set():
                raise JobCancelledError()
            if not inspection.is_compatible(self.settings.target_ios):
                raise IncompatibleIpaError(
                    f"IPA incompatible avec iOS {self.settings.target_ios} 32 bits : "
                    f"{inspection.compatibility_note(self.settings.target_ios)}. Installation refusée."
                )

            remote_filename = safe_remote_filename(
                record.title,
                record.version or inspection.version,
                record.provider,
                record.id,
            )
            file_size = target.stat().st_size
            self._update(
                job_id,
                status="transferring",
                progress=75,
                message="Transfert du paquet vers l'appareil…",
                filename=remote_filename,
                transfer_total_bytes=file_size,
                bytes_transferred=0,
                total_bytes=self._jobs[job_id].total_bytes or file_size,
            )

            last_transfer_update = [0.0]

            def on_transfer(sent: int, total: int) -> None:
                now = time.monotonic()
                if sent < total and now - last_transfer_update[0] < 0.12:
                    return
                last_transfer_update[0] = now
                pct = 75 + int(20 * sent / total) if total > 0 else 90
                self._update(
                    job_id,
                    bytes_transferred=sent,
                    transfer_total_bytes=total or file_size,
                    progress=min(95, max(75, pct)),
                )

            def on_stage(stage: str, message: str) -> None:
                if stage == "installing":
                    self._update(job_id, status="installing", progress=97, message=message)
                elif stage == "transferring":
                    self._update(job_id, message=message)

            outcome = self.device_manager.install(
                ipa_path=target,
                remote_filename=remote_filename,
                app_title=record.title,
                app_version=record.version or inspection.version,
                cancel_event=cancel_event,
                on_transfer=on_transfer,
                on_stage=on_stage,
            )
            if cancel_event.is_set() or outcome.status == "cancelled":
                raise JobCancelledError()
            result = InstallResult(
                status="installed" if outcome.status == "installed" else "transferred",
                message=outcome.message,
                remote_path=outcome.remote_path,
                device_backend=outcome.device_backend,
                device_label=outcome.device_label,
            )
            final_status: JobStatus = "completed" if outcome.status == "installed" else "transferred"
            self._update(
                job_id,
                status=final_status,
                progress=100,
                message=outcome.message,
                result=result,
                bytes_transferred=file_size,
                transfer_total_bytes=file_size,
                filename=remote_filename,
                error=None,
                error_code=None,
            )
        except JobCancelledError:
            self._update(
                job_id,
                status="cancelled",
                message="Installation annulée.",
                error=None,
                error_code=None,
            )
        except IncompatibleIpaError as exc:
            self._update(job_id, status="failed", message="IPA incompatible avec iOS 9", error=exc.message, error_code=exc.code)
        except DownloadError as exc:
            self._update(job_id, status="failed", message="Échec du téléchargement", error=exc.message, error_code=exc.code)
        except ProviderError as exc:
            self._update(job_id, status="failed", message="Fournisseur indisponible", error=exc.message, error_code=exc.code)
        except DeviceError as exc:
            self._update(job_id, status="failed", message=exc.label, error=exc.message, error_code=exc.code)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Unexpected failure in job %s", job_id)
            self._update(
                job_id,
                status="failed",
                message="Erreur interne",
                error=f"Erreur interne : {type(exc).__name__}: {exc}",
                error_code="internal_error",
            )
        finally:
            with self._lock:
                self._events.pop(job_id, None)
                self._futures.pop(job_id, None)
            self._prune()

    # -- package acquisition -------------------------------------------------

    def _cache_target(self, record: AppRecord) -> Path:
        key = cache_key_for(record.provider, record.id, record.download_url or "", record.version or "")
        return self.settings.ipa_cache_dir / f"{key}.ipa"

    def _obtain_package(
        self, job_id: str, record: AppRecord, cancel_event: threading.Event
    ) -> tuple[Path, IpaInspection, bool]:
        """Download (or reuse cache), verify and inspect the IPA."""
        try:
            provider = self.registry.get(record.provider)
        except ProviderError as exc:
            raise ProviderError(exc.message, "provider_unavailable") from exc

        target = self._cache_target(record)
        cache_hit = False
        inspection: IpaInspection | None = None

        # 1) Reuse a previously verified cached file when possible.
        if target.is_file() and target.stat().st_size > 0:
            try:
                inspection = inspect_ipa(target, verify_crc=self.settings.verify_crc)
                cache_hit = True
                size = target.stat().st_size
                self._update(
                    job_id,
                    progress=68,
                    message="Paquet déjà en cache — vérification…",
                    bytes_downloaded=size,
                    total_bytes=size,
                    cache_hit=True,
                )
            except IpaFormatError:
                try:
                    target.unlink()
                except OSError:
                    pass
                inspection = None

        # 2) Otherwise run the provider download.
        if not cache_hit:
            self._update(job_id, message="Téléchargement du paquet IPA…", progress=1)
            part = target.with_suffix(".ipa.part")
            try:
                self._download_package(job_id, provider, record, part, target, cancel_event)
            except Exception:
                try:
                    part.unlink()
                except OSError:
                    pass
                raise
            downloaded = target.stat().st_size
            self._update(
                job_id,
                progress=68,
                bytes_downloaded=downloaded,
                total_bytes=downloaded,
                message="Téléchargement terminé — vérification de l'archive…",
            )

        # 3) Verify ZIP + inspect Info.plist/Mach-O.
        self._update(
            job_id,
            status="verifying",
            progress=72,
            message="Vérification ZIP et analyse de l'IPA (Info.plist, Mach-O)…",
        )
        if inspection is None:
            try:
                inspection = inspect_ipa(target, verify_crc=self.settings.verify_crc)
            except IpaFormatError as exc:
                try:
                    target.unlink()
                except OSError:
                    pass
                raise DownloadError(
                    "invalid_ipa",
                    f"L'archive téléchargée n'est pas un IPA valide : {exc}",
                ) from exc
        if cancel_event.is_set():
            raise JobCancelledError()
        return target, inspection, cache_hit

    def _download_package(
        self,
        job_id: str,
        provider,
        record: AppRecord,
        part: Path,
        target: Path,
        cancel_event: threading.Event,
    ) -> None:
        part.parent.mkdir(parents=True, exist_ok=True)
        if (record.download_url or "").startswith("demo://"):
            materialize = getattr(provider, "materialize_ipa", None)
            if materialize is None:
                raise DownloadError("download_failed", "Ce fournisseur ne sait pas générer de paquet de démonstration.")
            try:
                count = int(materialize(record.id, part))
            except ProviderError as exc:
                raise DownloadError("download_failed", exc.message) from exc
            if cancel_event.is_set():
                raise JobCancelledError()
            if count <= 0 or not part.is_file() or part.stat().st_size <= 0:
                raise DownloadError("empty_download", "Le paquet de démonstration généré est vide.")
            os.replace(part, target)
            self._update(job_id, bytes_downloaded=count, total_bytes=count, progress=68)
            return

        url = record.download_url
        if not url:
            raise DownloadError("download_unavailable", "Aucune URL de téléchargement n'est disponible pour cette application.")

        timeout = httpx.Timeout(
            self.settings.download_read_timeout,
            connect=self.settings.download_connect_timeout,
            read=self.settings.download_read_timeout,
            write=30.0,
            pool=30.0,
        )
        downloaded = 0
        total: int | None = None
        last_update = 0.0
        max_bytes = self.settings.max_download_bytes
        try:
            with httpx.Client(
                follow_redirects=True,
                timeout=timeout,
                headers={"User-Agent": USER_AGENT},
                transport=self._http_transport,
            ) as client:
                with client.stream("GET", url) as response:
                    if response.status_code >= 400:
                        raise DownloadError(
                            "http_error",
                            f"Téléchargement impossible : l'archive a répondu HTTP {response.status_code}.",
                        )
                    length_header = response.headers.get("content-length")
                    expected: int | None = None
                    if length_header and length_header.strip().isdigit():
                        expected = int(length_header.strip())
                    elif record.size:
                        expected = record.size
                    if expected is not None and expected > max_bytes:
                        raise DownloadError(
                            "too_large",
                            f"Fichier trop volumineux ({expected} octets) : la limite configurée est de {max_bytes} octets.",
                        )
                    total = expected
                    self._update(job_id, total_bytes=total, bytes_downloaded=0, progress=1)
                    with part.open("wb") as handle:
                        for chunk in response.iter_bytes(65536):
                            if cancel_event.is_set():
                                raise JobCancelledError()
                            if not chunk:
                                continue
                            downloaded += len(chunk)
                            if downloaded > max_bytes:
                                raise DownloadError(
                                    "too_large",
                                    f"Téléchargement interrompu : la limite de {max_bytes} octets est dépassée.",
                                )
                            handle.write(chunk)
                            now = time.monotonic()
                            if now - last_update >= 0.15 or (total is not None and downloaded >= total):
                                pct = min(68, max(1, int(68 * downloaded / total))) if total else 5
                                self._update(job_id, progress=pct, bytes_downloaded=downloaded, total_bytes=total)
                                last_update = now
            if cancel_event.is_set():
                raise JobCancelledError()
            if downloaded <= 0:
                raise DownloadError("empty_download", "Le fichier téléchargé est vide.")
            if total is not None and downloaded != total:
                raise DownloadError(
                    "size_mismatch",
                    f"Taille inattendue : {downloaded} octets reçus au lieu de {total} annoncés. Téléchargement interrompu ou archive modifiée.",
                )
            os.replace(part, target)
            self._update(job_id, bytes_downloaded=downloaded, total_bytes=downloaded, progress=68)
        except DownloadError:
            raise
        except httpx.TimeoutException as exc:
            raise DownloadError(
                "download_timeout",
                "Délai dépassé pendant le téléchargement du paquet IPA. Réessaie avec une meilleure connexion.",
            ) from exc
        except httpx.HTTPError as exc:
            raise DownloadError(
                "download_failed",
                f"Téléchargement impossible : {type(exc).__name__} ({exc}).",
            ) from exc
        except JobCancelledError:
            raise
        except OSError as exc:
            raise DownloadError("download_failed", f"Écriture du paquet impossible : {exc}") from exc

    def _store_icon(self, record: AppRecord, inspection: IpaInspection) -> None:
        if not inspection.icon_bytes:
            return
        try:
            self.settings.ensure_dirs()
            path = self.settings.icon_cache_dir / f"{media_cache_name(record.provider, record.id)}.img"
            path.write_bytes(inspection.icon_bytes)
        except OSError:
            logger.warning("Could not cache extracted icon for %s/%s", record.provider, record.id)
