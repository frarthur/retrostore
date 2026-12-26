"""Mock device backend: simulates a jailbroken iOS 9 device for tests and demos."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Callable

from ..errors import JobCancelledError
from ..util import utc_now_iso
from .base import (
    DeviceAuthError,
    DeviceOfflineError,
    InstallOutcome,
)


class MockDeviceBackend:
    """Simulated device.

    mode:
      * ``success``  -> ready, ipainstaller "available", install completes;
      * ``transfer`` -> SSH ok, ipainstaller missing, ends as "transferred";
      * ``offline``  -> raises DeviceOfflineError;
      * ``auth``     -> raises DeviceAuthError.
    """

    def __init__(self, mode: str = "success", delay_ms: int = 450, target_ios: str = "9.3.5") -> None:
        self.mode = mode if mode in ("success", "transfer", "offline", "auth") else "success"
        self.delay = max(0, delay_ms) / 1000.0
        self.target_ios = target_ios
        self.installed: list[str] = []
        self.transferred: list[str] = []

    @property
    def label(self) -> str:
        if self.mode == "transfer":
            return "Appareil simulé (transfert seul)"
        return "Appareil simulé prêt"

    def _raise_if_broken(self) -> None:
        if self.mode == "offline":
            raise DeviceOfflineError(
                "Appareil simulé hors ligne : vérifie l'adresse IP, le Wi-Fi et que OpenSSH est démarré "
                "(passerelle vers 192.168.1.50:22 impossible)."
            )
        if self.mode == "auth":
            raise DeviceAuthError(
                "Authentification SSH refusée par l'appareil simulé : le mot de passe root est incorrect "
                "(« alpine » par défaut sur iOS 9)."
            )

    def get_status(self):
        from ..models import DeviceStatus

        self._raise_if_broken()
        if self.mode == "transfer":
            return DeviceStatus(
                backend="mock",
                connected=True,
                state="transferred_only",
                label=self.label,
                message=(
                    "SSH opérationnel (simulation), mais ipainstaller est absent : l'IPA sera transféré dans "
                    "/var/mobile/Documents pour une installation manuelle via Filza."
                ),
                arch="armv7",
                ios_version="9.3.5",
                jailbreak=True,
                cydia=True,
                filza=True,
                ipainstaller=False,
                ipainstaller_path=None,
                appsync=False,
                free_bytes=1_500_000_000,
                docs_writable=True,
                checked_at=utc_now_iso(),
                notes=["Mode simulation « transfert » : aucun ipainstaller détecté."],
            )
        return DeviceStatus(
            backend="mock",
            connected=True,
            state="ready",
            label=self.label,
            message="Appareil simulé prêt : SSH, jailbreak et ipainstaller sont simulés disponibles.",
            arch="armv7",
            ios_version="9.3.5",
            jailbreak=True,
            cydia=True,
            filza=True,
            ipainstaller=True,
            ipainstaller_path="/usr/bin/ipainstaller",
            appsync=True,
            free_bytes=1_500_000_000,
            docs_writable=True,
            checked_at=utc_now_iso(),
            notes=["Aucun appareil réel n'est contacté : bascule sur « SSH » dans les réglages pour installer sur l'iPad ou l'iPod."],
        )

    def install(
        self,
        *,
        local_path: Path,
        remote_filename: str,
        app_title: str,
        app_version: str | None,
        cancel_event: threading.Event,
        on_transfer: Callable[[int, int], None],
        on_stage: Callable[[str, str], None],
    ) -> InstallOutcome:
        self._raise_if_broken()
        if cancel_event.is_set():
            raise JobCancelledError()
        total = local_path.stat().st_size
        remote_path = f"/var/mobile/Documents/{remote_filename}"
        steps = 6
        sent = 0
        on_stage("transferring", f"Transfert simulé de {remote_filename} vers /var/mobile/Documents…")
        for index in range(1, steps + 1):
            if cancel_event.is_set():
                raise JobCancelledError()
            step_delay = self.delay / steps
            if step_delay > 0:
                time.sleep(step_delay)
            sent = int(total * index / steps)
            on_transfer(sent, total)
        if cancel_event.is_set():
            raise JobCancelledError()
        if self.mode == "transfer":
            self.transferred.append(remote_filename)
            on_stage("installing", "ipainstaller absent : basculement en transfert seul…")
            return InstallOutcome(
                status="transferred",
                message="Transféré — ouvrez Filza pour installer (appareil simulé).",
                remote_path=remote_path,
                device_backend="mock",
                device_label=self.label,
            )
        on_stage("installing", "Installation simulée via ipainstaller…")
        install_delay = max(self.delay, 0.05)
        if self.delay > 0:
            time.sleep(install_delay)
        if cancel_event.is_set():
            raise JobCancelledError()
        self.installed.append(remote_filename)
        return InstallOutcome(
            status="installed",
            message=f"« {app_title} » installé sur l'appareil simulé via ipainstaller.",
            remote_path=remote_path,
            device_backend="mock",
            device_label=self.label,
        )
