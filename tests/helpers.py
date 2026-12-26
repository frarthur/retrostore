"""Shared test helpers: fake providers, fake HTTP, fake SSH client."""

from __future__ import annotations

import socket
import threading
from pathlib import Path
from typing import Any, Callable

import httpx
import paramiko

from retrostore.config import Settings
from retrostore.db import SQLiteCache
from retrostore.devices.base import DeviceError, DeviceOfflineError, InstallOutcome
from retrostore.devices.ssh import SSHDeviceBackend, STATUS_COMMAND
from retrostore.models import AppRecord, DeviceStatus, ProviderInfo, ProviderSearchResult
from retrostore.pngtools import generate_app_icon
from retrostore.providers.base import AppNotFound, Provider, ProviderUnavailable
from retrostore.providers.registry import ProviderRegistry
from retrostore.synthetic import make_synthetic_ipa
from retrostore.util import is_compatible_ios9, normalize_architectures, public_icon_url, public_screenshot_url, utc_now_iso


# ---------------------------------------------------------------------------
# Fake providers


class StaticProvider(Provider):
    """In-memory provider used to test aggregation, API errors and jobs."""

    def __init__(
        self,
        cache: SQLiteCache,
        settings: Settings,
        info: ProviderInfo,
        records: list[AppRecord] | None = None,
        *,
        fail_search: bool = False,
        fail_get: bool = False,
        search_error: Exception | None = None,
    ) -> None:
        # Use an inert MockTransport client so closing never touches the network.
        client = httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(500)))
        super().__init__(cache, settings, client)
        self.info = info
        self.records = {r.id: r for r in (records or [])}
        self.fail_search = fail_search
        self.fail_get = fail_get
        self.search_error = search_error
        self.search_calls: list[dict[str, Any]] = []

    async def search(self, query, page, per_page, compatible_only, ios_version, device_model):
        self.search_calls.append(
            {"query": query, "page": page, "per_page": per_page, "compatible_only": compatible_only}
        )
        if self.search_error is not None:
            raise self.search_error
        if self.fail_search:
            raise ProviderUnavailable(f"{self.info.name} est en panne (simulation).", "provider_unavailable")
        tokens = query.lower().split()
        items = []
        for record in self.records.values():
            if compatible_only and record.compatible is not True:
                continue
            if tokens and not all(tok in (record.title + " " + (record.developer or "")).lower() for tok in tokens):
                continue
            items.append(record)
        start = (page - 1) * per_page
        sliced = items[start : start + per_page]
        return ProviderSearchResult(
            items=sliced,
            total=len(items),
            page=page,
            per_page=per_page,
            has_more=start + len(sliced) < len(items),
            notes=self._notes(),
        )

    def _notes(self) -> list[str]:
        return []

    async def get_app(self, app_id: str) -> AppRecord:
        if self.fail_get:
            raise ProviderUnavailable(f"{self.info.name} ne répond pas (simulation).")
        record = self.records.get(app_id)
        if record is None:
            raise AppNotFound("Application introuvable (fixture).")
        return record

    async def fetch_icon(self, app_id: str):
        return generate_app_icon(
            {"title": "F", "colors": ["#334155", "#0f172a", "#f59e0b", "#ffffff"], "glyph": ["########"] * 8}
        ), "image/png"

    async def fetch_screenshot(self, app_id: str, index: int):
        return None


class LocalPackageProvider(StaticProvider):
    """Provider serving a local synthetic package through the demo:// path."""

    def __init__(self, cache, settings, info, record: AppRecord, package_bytes: bytes) -> None:
        super().__init__(cache, settings, info, [record])
        self.package_bytes = package_bytes
        self.materialize_calls = 0

    def materialize_ipa(self, app_id: str, destination: Path) -> int:
        self.materialize_calls += 1
        destination.write_bytes(self.package_bytes)
        return len(self.package_bytes)


def make_record(
    app_id: str,
    provider: str,
    title: str,
    *,
    compatible: bool | None = True,
    installable: bool | None = None,
    version: str = "1.0",
    size: int | None = 12_345,
    min_ios: str = "8.0",
    architectures: list[str] | None = None,
    download_url: str | None = None,
    source_url: str | None = None,
    description: str = "Description de test.",
    genre: str = "Jeu",
    developer: str = "Studio Test",
) -> AppRecord:
    archs = normalize_architectures(architectures if architectures is not None else ["armv7"])
    return AppRecord(
        id=app_id,
        provider=provider,
        title=title,
        developer=developer,
        bundle_id=f"test.{provider}.{app_id}",
        version=version,
        description=description,
        genre=genre,
        icon_url=public_icon_url(provider, app_id),
        screenshots=[public_screenshot_url(provider, app_id, 0)],
        size=size,
        min_ios=min_ios,
        architectures=archs,
        compatible=compatible,
        compatibility_note="Note de compatibilité de test.",
        installable=(compatible if installable is None else installable),
        source_url=source_url,
        download_url=download_url or f"demo://{app_id}",
        extra={},
    )


def provider_info(pid: str, name: str, *, supports_filter: bool = True) -> ProviderInfo:
    return ProviderInfo(
        id=pid,
        name=name,
        description=f"Fournisseur de test {name}",
        homepage="https://example.test/",
        offline=True,
        bundled=True,
        supports_compatibility_filter=supports_filter,
        legal_note="Fixture de test.",
    )


# ---------------------------------------------------------------------------
# Fake SSH


class FakeExitChannel:
    def __init__(self, code: int = 0) -> None:
        self.code = code

    def recv_exit_status(self) -> int:
        return self.code


class FakeStream:
    def __init__(self, data: bytes | str = b"", code: int = 0) -> None:
        self._data = data.encode("utf-8") if isinstance(data, str) else data
        self.channel = FakeExitChannel(code)

    def read(self, size: int = -1) -> bytes:
        if size is None or size < 0:
            return self._data
        return self._data[:size]


class FakeSFTPFile:
    def __init__(self, sftp: "FakeSFTP", path: str) -> None:
        self.sftp = sftp
        self.path = path
        self.buffer = sftp.files.setdefault(path, bytearray())
        self.closed = False

    def set_pipelined(self, value: bool) -> None:
        pass

    def write(self, chunk: bytes) -> int:
        self.buffer.extend(chunk)
        if self.sftp.write_hook is not None:
            self.sftp.write_hook(self.path, len(self.buffer))
        return len(chunk)

    def close(self) -> None:
        self.closed = True


class FakeSFTP:
    def __init__(self, client: "FakeSSHClient") -> None:
        self.client = client
        self.files: dict[str, bytearray] = {}
        self.removed: list[str] = []
        self.closed = False
        self.write_hook: Callable[[str, int], None] | None = client.write_hook

    def open(self, path: str, mode: str = "rb") -> FakeSFTPFile:
        return FakeSFTPFile(self, path)

    def remove(self, path: str) -> None:
        self.removed.append(path)
        self.files.pop(path, None)

    def posix_remove(self, path: str) -> None:
        self.remove(path)

    def chmod(self, path: str, mode: int) -> None:
        pass

    def close(self) -> None:
        self.closed = True


DEFAULT_STATUS_VALUES: dict[str, str] = {
    "MODEL": "armv7",
    "OS": "9.3.5",
    "IPA": "/usr/bin/ipainstaller",
    "FILZA": "/Applications/Filza.app",
    "CYDIA": "yes",
    "APPSYNC": "yes",
    "FREE_KB": "1048576",
    "DOCS": "yes",
}


class FakeSSHClient:
    """Duck-typed paramiko.SSHClient used by SSHDeviceBackend tests."""

    def __init__(self, status_values: dict[str, str] | None = None) -> None:
        self.status_values = dict(DEFAULT_STATUS_VALUES)
        if status_values:
            self.status_values.update(status_values)
        self.connect_kwargs: dict[str, Any] | None = None
        self.connect_error: Exception | None = None
        self.commands: list[tuple[str, float | None]] = []
        self.closed = False
        self.policy: Any = None
        self.sftp: FakeSFTP | None = None
        self.write_hook: Callable[[str, int], None] | None = None
        self.install_code = 0
        self.install_stdout = b"done\n"
        self.install_stderr = b""
        self.mkdir_code = 0
        self.status_code = 0

    def set_missing_host_key_policy(self, policy: Any) -> None:
        self.policy = policy

    def connect(self, **kwargs: Any) -> None:
        self.connect_kwargs = kwargs
        if self.connect_error is not None:
            raise self.connect_error

    def _status_output(self) -> str:
        return "\n".join(f"RS_{key}={value}" for key, value in self.status_values.items()) + "\n"

    def exec_command(self, command: str, timeout: float | None = None):
        self.commands.append((command, timeout))
        if command == STATUS_COMMAND:
            return FakeStream(b"", 0), FakeStream(self._status_output(), self.status_code), FakeStream(b"", 0)
        if command.startswith("mkdir -p"):
            return FakeStream(b"", self.mkdir_code), FakeStream(b"", self.mkdir_code), FakeStream(b"mkdir failed", 0)
        if "ipainstaller" in command:
            return (
                FakeStream(b"", 0),
                FakeStream(self.install_stdout, self.install_code),
                FakeStream(self.install_stderr, 0),
            )
        return FakeStream(b"", 0), FakeStream(b"", 0), FakeStream(b"", 0)

    def open_sftp(self) -> FakeSFTP:
        self.sftp = FakeSFTP(self)
        return self.sftp

    def close(self) -> None:
        self.closed = True


def make_ssh_backend(fake: FakeSSHClient, **overrides: Any) -> SSHDeviceBackend:
    kwargs: dict[str, Any] = {
        "host": "192.168.1.50",
        "port": 22,
        "username": "root",
        "password": "alpine",
        "timeout": 2.0,
        "install_timeout": 5.0,
        "ssh_client_cls": lambda: fake,
    }
    kwargs.update(overrides)
    return SSHDeviceBackend(**kwargs)


# ---------------------------------------------------------------------------
# Device manager stubs


class StubSSHBackend:
    """Minimal stand-in returned by an injected ssh_backend_factory."""

    def __init__(self, config: Any, *, state: str = "ready", error: DeviceError | None = None) -> None:
        self.config = config
        self.state = state
        self.error = error
        self.probe_calls = 0

    def get_status(self) -> DeviceStatus:
        self.probe_calls += 1
        if self.error is not None:
            raise self.error
        if self.state == "transferred_only":
            return DeviceStatus(
                backend="ssh",
                connected=True,
                state="transferred_only",
                label="SSH connecté — transfert seul",
                message="ipainstaller absent (stub).",
                arch="armv7",
                ios_version="9.3.5",
                jailbreak=True,
                cydia=True,
                filza=True,
                ipainstaller=False,
                appsync=False,
                free_bytes=100_000_000,
                docs_writable=True,
                checked_at=utc_now_iso(),
            )
        return DeviceStatus(
            backend="ssh",
            connected=True,
            state="ready",
            label="Appareil prêt (SSH + ipainstaller)",
            message="SSH opérationnel (stub).",
            arch="armv7",
            ios_version="9.3.5",
            jailbreak=True,
            cydia=True,
            filza=True,
            ipainstaller=True,
            ipainstaller_path="/usr/bin/ipainstaller",
            appsync=True,
            free_bytes=500_000_000,
            docs_writable=True,
            checked_at=utc_now_iso(),
            notes=["Note de test."],
        )

    def install(self, **kwargs: Any) -> InstallOutcome:
        raise DeviceOfflineError("Installation non simulée par StubSSHBackend.")


# ---------------------------------------------------------------------------
# Generic helpers


def run(coro):
    """Run an async provider coroutine from synchronous pytest tests."""
    import asyncio

    return asyncio.run(coro)


def wait_for(predicate: Callable[[], Any], timeout: float = 5.0, interval: float = 0.01):
    import time

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(interval)
    raise AssertionError("condition not met before timeout")


def make_png(width: int = 20, height: int = 20, color: str = "#ff6b3d") -> bytes:
    from retrostore.pngtools import Canvas, hex_rgb

    return Canvas(width, height, hex_rgb(color)).to_png()


def new_registry(settings: Settings, providers: list[Provider]) -> tuple[ProviderRegistry, SQLiteCache]:
    cache = SQLiteCache(settings.db_path)
    return ProviderRegistry(providers, cache), cache
