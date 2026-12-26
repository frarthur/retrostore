"""Common device types and exceptions."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class DeviceConfig:
    backend: str = "mock"
    host: str = ""
    port: int = 22
    username: str = "root"
    password: str = "alpine"


class DeviceError(Exception):
    code = "device_error"
    state = "error"
    label = "Erreur de l'appareil"

    def __init__(self, message: str, code: str | None = None, state: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        if code:
            self.code = code
        if state:
            self.state = state


class DeviceOfflineError(DeviceError):
    code = "device_offline"
    state = "offline"
    label = "Appareil hors ligne"


class DeviceTimeoutError(DeviceOfflineError):
    code = "device_timeout"
    state = "offline"
    label = "Appareil hors ligne (délai dépassé)"


class DeviceAuthError(DeviceError):
    code = "device_auth_failed"
    state = "auth_failed"
    label = "Authentification refusée"


class DeviceInstallError(DeviceError):
    code = "install_failed"
    state = "error"
    label = "Échec de l'installation"


@dataclass
class InstallOutcome:
    status: str  # "installed" | "transferred"
    message: str
    remote_path: str | None = None
    device_backend: str = "mock"
    device_label: str = "Appareil"
