"""Device configuration + status cache + backend selection."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Callable

from ..config import Settings
from ..models import DeviceConfigPublic, DeviceConfigUpdate, DeviceStatus
from ..util import utc_now_iso
from .base import DeviceConfig, DeviceError, InstallOutcome
from .mock import MockDeviceBackend
from .ssh import SSHDeviceBackend

_STATUS_TTL = 3.0


class DeviceManager:
    def __init__(
        self,
        settings: Settings,
        *,
        ssh_backend_factory: Callable[[DeviceConfig], SSHDeviceBackend] | None = None,
        mock_backend_factory: Callable[[DeviceConfig], MockDeviceBackend] | None = None,
    ) -> None:
        self.settings = settings
        self._lock = threading.RLock()
        self._config = DeviceConfig(
            backend=settings.device_backend,
            host=settings.device_host,
            port=settings.device_port,
            username=settings.device_username,
            password=settings.device_password,
        )
        self._status: DeviceStatus | None = None
        self._status_at = 0.0
        self._ssh_factory = ssh_backend_factory or self._default_ssh
        self._mock_factory = mock_backend_factory or self._default_mock

    def _default_ssh(self, config: DeviceConfig) -> SSHDeviceBackend:
        return SSHDeviceBackend(
            config.host,
            config.port,
            config.username,
            config.password,
            timeout=self.settings.ssh_timeout,
            install_timeout=self.settings.ssh_install_timeout,
        )

    def _default_mock(self, config: DeviceConfig) -> MockDeviceBackend:
        return MockDeviceBackend(
            mode=self.settings.mock_mode,
            delay_ms=self.settings.mock_delay_ms,
            target_ios=self.settings.target_ios,
        )

    # -- configuration ------------------------------------------------------

    @property
    def config(self) -> DeviceConfig:
        with self._lock:
            return DeviceConfig(**vars(self._config))

    def public_config(self) -> DeviceConfigPublic:
        with self._lock:
            return DeviceConfigPublic(
                backend=self._config.backend,  # type: ignore[arg-type]
                host=self._config.host,
                port=self._config.port,
                username=self._config.username,
                has_password=bool(self._config.password),
            )

    def update_config(self, update: DeviceConfigUpdate) -> DeviceConfigPublic:
        with self._lock:
            backend = update.backend if update.backend in ("mock", "ssh") else "mock"
            host = (update.host or "").strip()
            username = (update.username or "").strip() or "root"
            self._config = DeviceConfig(
                backend=backend,
                host=host,
                port=int(update.port),
                username=username,
                password=update.password if update.password not in (None, "") else self._config.password,
            )
            # Changing config invalidates any cached probe.
            self._status = None
            self._status_at = 0.0
            return self.public_config()

    def _merged_for_test(self, update: DeviceConfigUpdate) -> DeviceConfig:
        with self._lock:
            current = self._config
        return DeviceConfig(
            backend=update.backend if update.backend in ("mock", "ssh") else "mock",
            host=(update.host or "").strip(),
            port=int(update.port),
            username=(update.username or "").strip() or "root",
            password=update.password if update.password not in (None, "") else current.password,
        )

    # -- probing ------------------------------------------------------------

    def _backend_for(self, config: DeviceConfig):
        if config.backend == "ssh":
            return self._ssh_factory(config)
        return self._mock_factory(config)

    @staticmethod
    def _error_status(config: DeviceConfig, exc: Exception) -> DeviceStatus:
        if isinstance(exc, DeviceError):
            return DeviceStatus(
                backend=config.backend,  # type: ignore[arg-type]
                connected=False,
                state=exc.state,  # type: ignore[arg-type]
                label=exc.label,
                message=exc.message,
                error_code=exc.code,
                checked_at=utc_now_iso(),
            )
        return DeviceStatus(
            backend=config.backend,  # type: ignore[arg-type]
            connected=False,
            state="error",
            label="Erreur de l'appareil",
            message=f"Erreur inattendue : {type(exc).__name__}: {exc}",
            error_code="device_error",
            checked_at=utc_now_iso(),
        )

    def probe(self, force: bool = False) -> DeviceStatus:
        with self._lock:
            if not force and self._status is not None and (time.monotonic() - self._status_at) < _STATUS_TTL:
                return self._status
            config = DeviceConfig(**vars(self._config))
        try:
            backend = self._backend_for(config)
            status = backend.get_status()
        except Exception as exc:  # noqa: BLE001
            status = self._error_status(config, exc)
        with self._lock:
            if vars(self._config) == vars(config):
                self._status = status
                self._status_at = time.monotonic()
        return status

    def test(self, update: DeviceConfigUpdate) -> DeviceStatus:
        """Probe using the submitted form values without persisting them."""
        config = self._merged_for_test(update)
        try:
            backend = self._backend_for(config)
            return backend.get_status()
        except Exception as exc:  # noqa: BLE001
            return self._error_status(config, exc)

    # -- install ------------------------------------------------------------

    def install(
        self,
        *,
        ipa_path: Path,
        remote_filename: str,
        app_title: str,
        app_version: str | None,
        cancel_event: threading.Event,
        on_transfer: Callable[[int, int], None],
        on_stage: Callable[[str, str], None],
    ) -> InstallOutcome:
        config = self.config
        backend = self._backend_for(config)
        return backend.install(
            local_path=ipa_path,
            remote_filename=remote_filename,
            app_title=app_title,
            app_version=app_version,
            cancel_event=cancel_event,
            on_transfer=on_transfer,
            on_stage=on_stage,
        )
