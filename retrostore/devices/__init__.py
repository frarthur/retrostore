"""Device backends: mock device (tests/demo) and real SSH installer."""

from .base import (
    DeviceAuthError,
    DeviceConfig,
    DeviceError,
    DeviceInstallError,
    DeviceOfflineError,
    DeviceTimeoutError,
    InstallOutcome,
)
from .manager import DeviceManager
from .mock import MockDeviceBackend
from .ssh import SSHDeviceBackend, configure_legacy_algorithms, legacy_transport_factory

__all__ = [
    "DeviceAuthError",
    "DeviceConfig",
    "DeviceError",
    "DeviceInstallError",
    "DeviceManager",
    "DeviceOfflineError",
    "DeviceTimeoutError",
    "InstallOutcome",
    "MockDeviceBackend",
    "SSHDeviceBackend",
    "configure_legacy_algorithms",
    "legacy_transport_factory",
]
