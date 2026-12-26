"""Provider registry and factory."""

from __future__ import annotations

from typing import Iterable

from ..config import ALL_PROVIDER_IDS, Settings
from ..db import SQLiteCache
from ..models import ProviderInfo
from .base import Provider, ProviderError
from .demo import DemoProvider
from .internetarchive import InternetArchiveProvider
from .legacystore import LegacyStoreProvider


class UnknownProvider(ProviderError):
    code = "unknown_provider"


class ProviderRegistry:
    def __init__(self, providers: Iterable[Provider], cache: SQLiteCache) -> None:
        self.cache = cache
        self._providers: dict[str, Provider] = {}
        for provider in providers:
            self._providers[provider.info.id] = provider

    @property
    def ids(self) -> list[str]:
        return list(self._providers.keys())

    def get(self, provider_id: str) -> Provider:
        provider = self._providers.get(provider_id)
        if provider is None:
            raise UnknownProvider(f"Fournisseur inconnu : {provider_id}.")
        return provider

    def has(self, provider_id: str) -> bool:
        return provider_id in self._providers

    def infos(self) -> list[ProviderInfo]:
        return [p.info for p in self._providers.values()]

    async def aclose(self) -> None:
        for provider in self._providers.values():
            try:
                await provider.aclose()
            except Exception:
                pass


def build_registry(settings: Settings, cache: SQLiteCache, *, client=None) -> ProviderRegistry:
    """Instantiate enabled providers in the configured order."""
    providers: list[Provider] = []
    for provider_id in settings.providers:
        if provider_id == "demo":
            providers.append(DemoProvider(cache, settings, client=None))
        elif provider_id == "legacystore":
            providers.append(LegacyStoreProvider(cache, settings, client=client))
        elif provider_id == "internetarchive":
            providers.append(InternetArchiveProvider(cache, settings, client=client))
        elif provider_id in ALL_PROVIDER_IDS:
            continue
    if not providers:
        providers.append(DemoProvider(cache, settings, client=None))
    return ProviderRegistry(providers, cache)
