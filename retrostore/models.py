"""Pydantic models shared by providers, API routes and background jobs."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, computed_field

JobStatus = Literal[
    "queued",
    "downloading",
    "verifying",
    "transferring",
    "installing",
    "completed",
    "transferred",
    "failed",
    "cancelled",
]

ACTIVE_JOB_STATUSES: tuple[str, ...] = ("queued", "downloading", "verifying", "transferring", "installing")
TERMINAL_JOB_STATUSES: tuple[str, ...] = ("completed", "transferred", "failed", "cancelled")


class ProviderInfo(BaseModel):
    id: str
    name: str
    description: str
    homepage: str
    offline: bool = False
    bundled: bool = False
    supports_compatibility_filter: bool = True
    legal_note: str = ""


class AppRecord(BaseModel):
    """Normalised app record returned by every provider."""

    id: str
    provider: str
    title: str
    developer: str | None = None
    bundle_id: str | None = None
    version: str | None = None
    description: str = ""
    genre: str | None = None
    icon_url: str = ""
    screenshots: list[str] = Field(default_factory=list)
    size: int | None = None
    min_ios: str | None = None
    architectures: list[str] = Field(default_factory=list)
    compatible: bool | None = None
    compatibility_note: str | None = None
    installable: bool | None = None
    source_url: str | None = None

    # Internal fields: never serialised in API responses.
    download_url: str | None = Field(default=None, exclude=True)
    remote_icon_url: str | None = Field(default=None, exclude=True)
    remote_screenshots: list[str] = Field(default_factory=list, exclude=True)
    extra: dict[str, Any] = Field(default_factory=dict, exclude=True)


class ProviderSearchResult(BaseModel):
    items: list[AppRecord] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    per_page: int = 12
    has_more: bool = False
    notes: list[str] = Field(default_factory=list)


class SearchError(BaseModel):
    provider: str
    code: str
    message: str


class SearchResponse(BaseModel):
    query: str = ""
    provider: str = "all"
    page: int = 1
    per_page: int = 12
    total: int = 0
    has_more: bool = False
    results: list[AppRecord] = Field(default_factory=list)
    errors: list[SearchError] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    providers_used: list[str] = Field(default_factory=list)
    target_ios: str = "9.3.5"
    device_model: str = "iPad2,5"


# ---------------------------------------------------------------------------
# Device


DeviceBackendName = Literal["mock", "ssh"]
DeviceState = Literal["unknown", "ready", "transferred_only", "offline", "auth_failed", "error"]


class DeviceConfigUpdate(BaseModel):
    backend: DeviceBackendName = "mock"
    host: str = Field(default="", max_length=255)
    port: int = Field(default=22, ge=1, le=65535)
    username: str = Field(default="root", min_length=1, max_length=64)
    password: str | None = Field(default=None, max_length=256)


class DeviceConfigPublic(BaseModel):
    backend: DeviceBackendName
    host: str
    port: int
    username: str
    has_password: bool
    password_note: str = "Le mot de passe reste en mémoire du serveur et n'est jamais écrit sur disque ni renvoyé par l'API."
    default_ssh_options: str = (
        "HostKeyAlgorithms=+ssh-rsa PubkeyAcceptedAlgorithms=+ssh-rsa "
        "KexAlgorithms=+diffie-hellman-group14-sha1,diffie-hellman-group1-sha1 "
        "Ciphers=+aes128-cbc,3des-cbc MACs=+hmac-sha1"
    )


class DeviceStatus(BaseModel):
    backend: DeviceBackendName
    connected: bool = False
    state: DeviceState = "unknown"
    label: str = "État inconnu"
    message: str = ""
    error_code: str | None = None
    arch: str | None = None
    ios_version: str | None = None
    jailbreak: bool | None = None
    cydia: bool | None = None
    filza: bool | None = None
    ipainstaller: bool | None = None
    ipainstaller_path: str | None = None
    appsync: bool | None = None
    free_bytes: int | None = None
    docs_writable: bool | None = None
    checked_at: str | None = None
    notes: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# IPA inspection


class InspectionSummary(BaseModel):
    bundle_id: str | None = None
    name: str | None = None
    version: str | None = None
    build: str | None = None
    min_ios: str | None = None
    device_family: list[int] = Field(default_factory=list)
    architectures: list[str] = Field(default_factory=list)
    executable: str | None = None
    icon_found: bool = False
    icon_bytes: int | None = None
    file_size: int | None = None


# ---------------------------------------------------------------------------
# Jobs


class InstallRequest(BaseModel):
    provider: str = Field(min_length=1, max_length=64)
    app_id: str = Field(min_length=1, max_length=512)


class InstallResult(BaseModel):
    status: Literal["installed", "transferred"]
    message: str
    remote_path: str | None = None
    device_backend: str | None = None
    device_label: str | None = None


class Job(BaseModel):
    job_id: str
    provider: str
    app_id: str
    app_title: str
    app_version: str | None = None
    app_icon_url: str = ""
    status: JobStatus = "queued"
    progress: int = 0
    message: str = "En attente…"
    error: str | None = None
    error_code: str | None = None
    cancel_requested: bool = False
    cache_hit: bool = False
    bytes_downloaded: int = 0
    total_bytes: int | None = None
    bytes_transferred: int = 0
    transfer_total_bytes: int | None = None
    filename: str | None = None
    file_size: int | None = None
    inspection: InspectionSummary | None = None
    result: InstallResult | None = None
    created_at: str
    updated_at: str
    started_at: str | None = None
    finished_at: str | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def can_cancel(self) -> bool:
        return self.status in ACTIVE_JOB_STATUSES and not self.cancel_requested

    @computed_field  # type: ignore[prop-decorator]
    @property
    def active(self) -> bool:
        return self.status in ACTIVE_JOB_STATUSES


class InstallResponse(BaseModel):
    job: Job
    deduplicated: bool = False


class JobListResponse(BaseModel):
    jobs: list[Job] = Field(default_factory=list)
    active: int = 0


# ---------------------------------------------------------------------------
# Misc API envelopes


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    name: str = "RetroStore"
    version: str
    time: str
    providers: list[str] = Field(default_factory=list)
    active_jobs: int = 0
    device_backend: str = "mock"
    target_ios: str = "9.3.5"


class ProviderListResponse(BaseModel):
    providers: list[ProviderInfo] = Field(default_factory=list)
    target_ios: str = "9.3.5"
    default_device_model: str = "iPad2,5"


class MessageResponse(BaseModel):
    message: str
