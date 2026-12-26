"""Provider interface shared by Demo, Legacy Store and Internet Archive."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

import httpx

from ..config import Settings
from ..db import SQLiteCache
from ..models import AppRecord, ProviderInfo, ProviderSearchResult
from ..util import USER_AGENT


class ProviderError(Exception):
    code = "provider_error"

    def __init__(self, message: str, code: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        if code:
            self.code = code


class ProviderUnavailable(ProviderError):
    code = "provider_unavailable"


class AppNotFound(ProviderError):
    code = "app_not_found"


class Provider(ABC):
    """A catalogue of archived apps.

    Providers only read public endpoints; they never store binaries in the
    repository. Results are normalised to :class:`AppRecord`.
    """

    info: ProviderInfo

    def __init__(self, cache: SQLiteCache, settings: Settings, client: httpx.AsyncClient | None = None) -> None:
        self.cache = cache
        self.settings = settings
        self._owns_client = client is None
        self.client = client or httpx.AsyncClient(
            timeout=httpx.Timeout(settings.http_timeout, connect=min(10.0, settings.http_timeout)),
            follow_redirects=True,
            headers={"User-Agent": USER_AGENT},
        )

    async def aclose(self) -> None:
        if self._owns_client:
            await self.client.aclose()

    @abstractmethod
    async def search(
        self,
        query: str,
        page: int,
        per_page: int,
        compatible_only: bool,
        ios_version: str,
        device_model: str,
    ) -> ProviderSearchResult:
        """Return one page of normalised results."""

    @abstractmethod
    async def get_app(self, app_id: str) -> AppRecord:
        """Return full detail for one app, or raise AppNotFound."""

    @abstractmethod
    async def fetch_icon(self, app_id: str) -> tuple[bytes, str] | None:
        """Return (image bytes, content type) or None when no icon exists."""

    @abstractmethod
    async def fetch_screenshot(self, app_id: str, index: int) -> tuple[bytes, str] | None:
        """Return a screenshot image or None."""

    async def cached_json(self, key: str, ttl: int, url: str, *, params: Any = None) -> Any:
        """GET a JSON document with SQLite caching and uniform French errors."""
        cached = self.cache.get_json(key)
        if cached is not None:
            return cached
        try:
            response = await self.client.get(url, params=params)
        except httpx.TimeoutException as exc:
            raise ProviderUnavailable(f"{self.info.name} ne répond pas (délai dépassé).") from exc
        except httpx.HTTPError as exc:
            raise ProviderUnavailable(f"{self.info.name} est injoignable : {type(exc).__name__}.") from exc
        if response.status_code == 404:
            raise AppNotFound("Ressource introuvable sur le fournisseur.")
        if response.status_code >= 400:
            raise ProviderUnavailable(f"{self.info.name} a renvoyé une erreur HTTP {response.status_code}.")
        try:
            data = response.json()
        except ValueError as exc:
            raise ProviderUnavailable(f"{self.info.name} a renvoyé une réponse illisible.") from exc
        if ttl > 0:
            self.cache.set_json(key, data, ttl)
        return data

    async def fetch_image(self, url: str, *, max_bytes: int = 8 * 1024 * 1024) -> tuple[bytes, str] | None:
        """Download a remote image, returning None on any failure (callers use a placeholder)."""
        try:
            response = await self.client.get(url)
            if response.status_code != 200:
                return None
            content = response.content
            if not content or len(content) > max_bytes:
                return None
            content_type = (response.headers.get("content-type") or "").split(";")[0].strip().lower()
            if not content_type.startswith("image/"):
                return None
            return content, content_type
        except httpx.HTTPError:
            return None
