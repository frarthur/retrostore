"""FastAPI application: JSON API + static iOS 9 friendly frontend."""

from __future__ import annotations

import asyncio
import logging
import re
from contextlib import asynccontextmanager
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import __version__
from .config import Settings
from .db import SQLiteCache
from .devices.manager import DeviceManager
from .errors import IncompatibleIpaError
from .jobs import JobManager
from .models import (
    AppRecord,
    DeviceConfigPublic,
    DeviceConfigUpdate,
    DeviceStatus,
    HealthResponse,
    InstallRequest,
    InstallResponse,
    Job,
    JobListResponse,
    MessageResponse,
    ProviderListResponse,
    SearchError,
    SearchResponse,
)
from .pngtools import generate_placeholder_icon
from .providers.base import AppNotFound, ProviderError, ProviderUnavailable
from .providers.registry import ProviderRegistry, UnknownProvider, build_registry
from .util import (
    media_cache_name,
    sniff_image_type,
    utc_now_iso,
)

logger = logging.getLogger("retrostore.api")


def _device_model(value: str) -> str:
    value = (value or "").strip()
    return value if re.match(r"^(iPad|iPod|iPhone)\d+,\d+$", value) else "iPad2,5"


def _placeholder_png(settings: Settings) -> bytes:
    path = settings.static_dir / "img" / "placeholder.png"
    if path.is_file():
        try:
            return path.read_bytes()
        except OSError:
            pass
    return generate_placeholder_icon()


def _provider_http_error(exc: ProviderError) -> HTTPException:
    if isinstance(exc, AppNotFound) or isinstance(exc, UnknownProvider):
        return HTTPException(status_code=404, detail=exc.message)
    if isinstance(exc, ProviderUnavailable):
        return HTTPException(status_code=502, detail=exc.message)
    return HTTPException(status_code=502, detail=exc.message)


async def _search_impl(
    registry: ProviderRegistry,
    settings: Settings,
    *,
    provider: str,
    query: str,
    page: int,
    per_page: int,
    compatible_only: bool,
    device_model: str,
) -> SearchResponse:
    target_ios = settings.target_ios
    provider = (provider or "all").strip().lower()
    if provider != "all":
        try:
            selected = registry.get(provider)
        except UnknownProvider as exc:
            raise HTTPException(status_code=404, detail=exc.message) from exc
        try:
            result = await selected.search(query, page, per_page, compatible_only, target_ios, device_model)
        except ProviderError as exc:
            raise _provider_http_error(exc) from exc
        return SearchResponse(
            query=query,
            provider=provider,
            page=page,
            per_page=per_page,
            total=result.total,
            has_more=result.has_more,
            results=result.items,
            notes=list(result.notes),
            providers_used=[provider],
            target_ios=target_ios,
            device_model=device_model,
        )

    enabled = [registry.get(pid) for pid in registry.ids]
    notes: list[str] = []
    tasks: list[tuple[str, Any]] = []
    for p in enabled:
        if compatible_only and not p.info.supports_compatibility_filter:
            notes.append(
                f"{p.info.name} ignoré : sa compatibilité iOS 9 n'est connue qu'après analyse de l'IPA. "
                "Choisis « Tous » pour afficher ses résultats."
            )
            continue
        tasks.append(
            (
                p.info.id,
                p.search(query, page, per_page, compatible_only, target_ios, device_model),
            )
        )

    outcomes = await asyncio.gather(*(coro for _, coro in tasks), return_exceptions=True) if tasks else []
    errors: list[SearchError] = []
    succeeded: list[tuple[str, Any]] = []
    for (pid, _), outcome in zip(tasks, outcomes):
        if isinstance(outcome, Exception):
            if isinstance(outcome, ProviderError):
                errors.append(SearchError(provider=pid, code=outcome.code, message=outcome.message))
            else:
                logger.exception("Provider %s search crashed", pid, exc_info=outcome)
                errors.append(
                    SearchError(provider=pid, code="provider_error", message=f"Erreur interne du fournisseur {pid}.")
                )
            continue
        succeeded.append((pid, outcome))
        for note in outcome.notes:
            if note not in notes:
                notes.append(note)

    # Round-robin merge so the first page mixes real and demo results.
    merged: list[AppRecord] = []
    if succeeded:
        max_len = max(len(result.items) for _, result in succeeded)
        for idx in range(max_len):
            for _pid, result in succeeded:
                if idx < len(result.items):
                    merged.append(result.items[idx])
    total = sum(result.total for _, result in succeeded)
    has_more = any(result.has_more for _, result in succeeded)
    return SearchResponse(
        query=query,
        provider="all",
        page=page,
        per_page=per_page,
        total=total,
        has_more=has_more,
        results=merged,
        errors=errors,
        notes=notes,
        providers_used=[pid for pid, _ in succeeded],
        target_ios=target_ios,
        device_model=device_model,
    )


def create_app(
    settings: Settings | None = None,
    *,
    registry: ProviderRegistry | None = None,
    device_manager: DeviceManager | None = None,
    http_transport: httpx.BaseTransport | None = None,
) -> FastAPI:
    """Application factory. Dependencies are injectable for tests."""
    settings = settings or Settings.from_env()
    settings.ensure_dirs()
    cache = registry.cache if registry is not None else SQLiteCache(settings.db_path)
    if registry is None:
        registry = build_registry(settings, cache)
    if device_manager is None:
        device_manager = DeviceManager(settings)
    job_manager = JobManager(
        settings,
        cache,
        registry,
        device_manager,
        http_transport=http_transport,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        job_manager.shutdown()
        await registry.aclose()

    app = FastAPI(
        title="RetroStore",
        version=__version__,
        description="Boutique rétro auto-hébergée pour appareils iOS 9 32 bits jailbreakés.",
        docs_url=None,
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.cache = cache
    app.state.registry = registry
    app.state.device_manager = device_manager
    app.state.job_manager = job_manager

    @app.middleware("http")
    async def security_and_cache_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        path = request.url.path
        if path == "/" or path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    # -- frontend -----------------------------------------------------------

    @app.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        index_path = settings.static_dir / "index.html"
        if not index_path.is_file():
            raise HTTPException(status_code=500, detail="Interface introuvable (static/index.html manquant).")
        return FileResponse(index_path, media_type="text/html; charset=utf-8", headers={"Cache-Control": "no-store"})

    @app.get("/favicon.ico", include_in_schema=False)
    async def favicon() -> Response:
        for name in ("img/favicon.png", "img/apple-touch-icon.png"):
            path = settings.static_dir / name
            if path.is_file():
                return FileResponse(path, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})
        return Response(status_code=204)

    # -- health / providers -------------------------------------------------

    @app.get("/api/health", response_model=HealthResponse)
    async def health() -> HealthResponse:
        return HealthResponse(
            version=__version__,
            time=utc_now_iso(),
            providers=registry.ids,
            active_jobs=job_manager.active_count(),
            device_backend=device_manager.config.backend,
            target_ios=settings.target_ios,
        )

    @app.get("/api/providers", response_model=ProviderListResponse)
    async def providers() -> ProviderListResponse:
        return ProviderListResponse(
            providers=registry.infos(),
            target_ios=settings.target_ios,
            default_device_model=settings.default_device_model,
        )

    # -- search / apps ------------------------------------------------------

    @app.get("/api/search", response_model=SearchResponse)
    async def search(
        q: str = Query(default="", max_length=200),
        provider: str = Query(default="all", max_length=64),
        page: int = Query(default=1, ge=1, le=100),
        per_page: int = Query(default=12, ge=1, le=50),
        compatible: bool = Query(default=True),
        device_model: str = Query(default=settings.default_device_model, max_length=64),
    ) -> SearchResponse:
        return await _search_impl(
            registry,
            settings,
            provider=provider,
            query=q.strip(),
            page=page,
            per_page=per_page,
            compatible_only=compatible,
            device_model=_device_model(device_model),
        )

    @app.get("/api/apps/{provider}/{app_id}", response_model=AppRecord)
    async def app_detail(provider: str, app_id: str) -> AppRecord:
        try:
            selected = registry.get(provider)
            return await selected.get_app(app_id)
        except ProviderError as exc:
            raise _provider_http_error(exc) from exc

    @app.get("/api/apps/{provider}/{app_id}/icon")
    async def app_icon(provider: str, app_id: str) -> Response:
        cache_path = settings.icon_cache_dir / f"{media_cache_name(provider, app_id)}.img"
        if cache_path.is_file():
            try:
                data = cache_path.read_bytes()
                mime = sniff_image_type(data)
                if mime:
                    return Response(content=data, media_type=mime, headers={"Cache-Control": "no-store"})
                cache_path.unlink(missing_ok=True)
            except OSError:
                pass
        try:
            selected = registry.get(provider)
            fetched = await selected.fetch_icon(app_id)
        except Exception:  # noqa: BLE001 - icons must never break the UI
            fetched = None
        if fetched:
            data, _content_type = fetched
            mime = sniff_image_type(data)
            if mime:
                try:
                    settings.ensure_dirs()
                    cache_path.write_bytes(data)
                except OSError:
                    pass
                return Response(content=data, media_type=mime, headers={"Cache-Control": "no-store"})
        return Response(content=_placeholder_png(settings), media_type="image/png", headers={"Cache-Control": "no-store"})

    @app.get("/api/apps/{provider}/{app_id}/screenshot/{index}")
    async def app_screenshot(provider: str, app_id: str, index: int) -> Response:
        if index < 0 or index > 9:
            raise HTTPException(status_code=404, detail="Capture d'écran introuvable.")
        cache_path = settings.screenshot_cache_dir / f"{media_cache_name(provider, app_id, str(index))}.img"
        if cache_path.is_file():
            try:
                data = cache_path.read_bytes()
                mime = sniff_image_type(data)
                if mime:
                    return Response(content=data, media_type=mime, headers={"Cache-Control": "public, max-age=86400"})
                cache_path.unlink(missing_ok=True)
            except OSError:
                pass
        try:
            selected = registry.get(provider)
            fetched = await selected.fetch_screenshot(app_id, index)
        except Exception:  # noqa: BLE001
            fetched = None
        if not fetched:
            raise HTTPException(status_code=404, detail="Capture d'écran introuvable.")
        data, content_type = fetched
        mime = sniff_image_type(data) or (content_type if content_type.startswith("image/") else "image/png")
        try:
            settings.ensure_dirs()
            cache_path.write_bytes(data)
        except OSError:
            pass
        return Response(content=data, media_type=mime, headers={"Cache-Control": "public, max-age=86400"})

    # -- install jobs -------------------------------------------------------

    @app.post("/api/install", response_model=InstallResponse, status_code=202)
    async def install(payload: InstallRequest) -> InstallResponse:
        try:
            selected = registry.get(payload.provider.strip().lower())
        except UnknownProvider as exc:
            raise HTTPException(status_code=404, detail=exc.message) from exc
        try:
            record = await selected.get_app(payload.app_id)
        except ProviderError as exc:
            raise _provider_http_error(exc) from exc
        try:
            job, deduplicated = job_manager.submit(record)
        except IncompatibleIpaError as exc:
            raise HTTPException(status_code=409, detail=exc.message) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        return InstallResponse(job=job, deduplicated=deduplicated)

    @app.get("/api/jobs", response_model=JobListResponse)
    async def jobs(limit: int = Query(default=50, ge=1, le=200)) -> JobListResponse:
        items = job_manager.list_jobs(limit)
        return JobListResponse(jobs=items, active=job_manager.active_count())

    @app.get("/api/jobs/{job_id}", response_model=Job)
    async def job_detail(job_id: str) -> Job:
        job = job_manager.get_job(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Tâche introuvable.")
        return job

    @app.post("/api/jobs/{job_id}/cancel", response_model=Job)
    async def job_cancel(job_id: str) -> Job:
        job, _requested = job_manager.cancel(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Tâche introuvable.")
        return job

    # -- device -------------------------------------------------------------

    def _validate_device_update(payload: DeviceConfigUpdate) -> DeviceConfigUpdate:
        if payload.backend == "ssh" and not payload.host.strip():
            raise HTTPException(status_code=400, detail="Adresse IP ou nom d'hôte requis pour le mode SSH.")
        if not payload.username.strip():
            raise HTTPException(status_code=400, detail="Nom d'utilisateur SSH requis.")
        return payload

    @app.get("/api/device/config", response_model=DeviceConfigPublic)
    async def device_config() -> DeviceConfigPublic:
        return device_manager.public_config()

    @app.put("/api/device/config", response_model=DeviceConfigPublic)
    async def device_config_update(payload: DeviceConfigUpdate) -> DeviceConfigPublic:
        return device_manager.update_config(_validate_device_update(payload))

    @app.get("/api/device/status", response_model=DeviceStatus)
    def device_status(refresh: bool = Query(default=False)) -> DeviceStatus:
        return device_manager.probe(force=refresh)

    @app.post("/api/device/test", response_model=DeviceStatus)
    def device_test(payload: DeviceConfigUpdate) -> DeviceStatus:
        return device_manager.test(_validate_device_update(payload))

    @app.post("/api/cache/clear", response_model=MessageResponse)
    async def cache_clear() -> MessageResponse:
        cache.clear_cache()
        return MessageResponse(message="Cache de métadonnées vidé.")

    # Static assets are last so API routes win.
    app.mount("/static", StaticFiles(directory=str(settings.static_dir)), name="static")
    return app
