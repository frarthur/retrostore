"""Runtime configuration (environment variables + CLI overrides)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
REPO_DIR = PACKAGE_DIR.parent
DEFAULT_STATIC_DIR = PACKAGE_DIR / "static"

ALL_PROVIDER_IDS = ("demo", "legacystore", "internetarchive")


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _env_int(name: str, default: int, minimum: int | None = None) -> int:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    if minimum is not None and value < minimum:
        return minimum
    return value


def _env_float(name: str, default: float, minimum: float | None = None) -> float:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = float(raw)
    except ValueError:
        return default
    if minimum is not None and value < minimum:
        return minimum
    return value


@dataclass
class Settings:
    data_dir: Path = field(default_factory=lambda: REPO_DIR / "data")
    providers: tuple[str, ...] = ALL_PROVIDER_IDS
    static_dir: Path = DEFAULT_STATIC_DIR

    # HTTP clients / provider caches
    http_timeout: float = 20.0
    legacy_ttl: int = 900
    legacy_detail_ttl: int = 6 * 3600
    ia_search_ttl: int = 900
    ia_meta_ttl: int = 24 * 3600

    # Download / install job settings
    job_workers: int = 1
    max_download_bytes: int = 2 * 1024 * 1024 * 1024
    download_connect_timeout: float = 15.0
    download_read_timeout: float = 60.0
    verify_crc: bool = True

    # Device defaults (kept in memory only; never written to disk)
    device_backend: str = "mock"
    device_host: str = ""
    device_port: int = 22
    device_username: str = "root"
    device_password: str = "alpine"
    ssh_timeout: float = 8.0
    ssh_install_timeout: float = 120.0
    mock_mode: str = "success"
    mock_delay_ms: int = 450

    # Store defaults
    target_ios: str = "9.3.5"
    default_device_model: str = "iPad2,5"

    def __post_init__(self) -> None:
        self.data_dir = Path(self.data_dir).expanduser().resolve()
        self.static_dir = Path(self.static_dir)
        self.providers = tuple(p.strip().lower() for p in self.providers if p.strip())
        self.target_ios = str(self.target_ios or "9.3.5")
        if self.device_backend not in ("mock", "ssh"):
            self.device_backend = "mock"
        if self.mock_mode not in ("success", "transfer", "offline", "auth"):
            self.mock_mode = "success"
        self.job_workers = max(1, int(self.job_workers))
        self.max_download_bytes = max(1024 * 1024, int(self.max_download_bytes))

    @property
    def db_path(self) -> Path:
        return self.data_dir / "retrostore.db"

    @property
    def ipa_cache_dir(self) -> Path:
        return self.data_dir / "cache" / "ipas"

    @property
    def icon_cache_dir(self) -> Path:
        return self.data_dir / "cache" / "icons"

    @property
    def screenshot_cache_dir(self) -> Path:
        return self.data_dir / "cache" / "screenshots"

    def ensure_dirs(self) -> None:
        for path in (self.data_dir, self.ipa_cache_dir, self.icon_cache_dir, self.screenshot_cache_dir):
            path.mkdir(parents=True, exist_ok=True)

    @classmethod
    def from_env(cls) -> "Settings":
        providers_raw = os.environ.get("RETROSTORE_PROVIDERS", "demo,legacystore,internetarchive")
        providers = tuple(p.strip().lower() for p in providers_raw.split(",") if p.strip())
        data_dir = Path(os.environ.get("RETROSTORE_DATA_DIR") or (REPO_DIR / "data"))
        return cls(
            data_dir=data_dir,
            providers=providers or ALL_PROVIDER_IDS,
            http_timeout=_env_float("RETROSTORE_HTTP_TIMEOUT", 20.0, 1.0),
            legacy_ttl=_env_int("RETROSTORE_LEGACY_TTL", 900, 0),
            legacy_detail_ttl=_env_int("RETROSTORE_LEGACY_DETAIL_TTL", 6 * 3600, 0),
            ia_search_ttl=_env_int("RETROSTORE_IA_SEARCH_TTL", 900, 0),
            ia_meta_ttl=_env_int("RETROSTORE_IA_META_TTL", 24 * 3600, 0),
            job_workers=_env_int("RETROSTORE_JOB_WORKERS", 1, 1),
            max_download_bytes=_env_int("RETROSTORE_MAX_DOWNLOAD_MB", 2048, 1) * 1024 * 1024,
            download_connect_timeout=_env_float("RETROSTORE_DOWNLOAD_CONNECT_TIMEOUT", 15.0, 1.0),
            download_read_timeout=_env_float("RETROSTORE_DOWNLOAD_READ_TIMEOUT", 60.0, 1.0),
            verify_crc=_env_bool("RETROSTORE_VERIFY_CRC", True),
            device_backend=os.environ.get("RETROSTORE_DEVICE_BACKEND", "mock").strip().lower(),
            device_host=os.environ.get("RETROSTORE_DEVICE_HOST", "").strip(),
            device_port=_env_int("RETROSTORE_DEVICE_PORT", 22, 1),
            device_username=os.environ.get("RETROSTORE_DEVICE_USER", "root").strip() or "root",
            device_password=os.environ.get("RETROSTORE_DEVICE_PASSWORD", "alpine"),
            ssh_timeout=_env_float("RETROSTORE_SSH_TIMEOUT", 8.0, 1.0),
            ssh_install_timeout=_env_float("RETROSTORE_SSH_INSTALL_TIMEOUT", 120.0, 5.0),
            mock_mode=os.environ.get("RETROSTORE_MOCK_MODE", "success").strip().lower(),
            mock_delay_ms=_env_int("RETROSTORE_MOCK_DELAY_MS", 450, 0),
            target_ios=os.environ.get("RETROSTORE_TARGET_IOS", "9.3.5").strip() or "9.3.5",
            default_device_model=os.environ.get("RETROSTORE_DEFAULT_DEVICE_MODEL", "iPad2,5").strip() or "iPad2,5",
        )
