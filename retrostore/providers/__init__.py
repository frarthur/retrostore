"""Pluggable content providers for RetroStore."""

from .base import AppNotFound, Provider, ProviderError, ProviderUnavailable
from .demo import DemoProvider
from .internetarchive import InternetArchiveProvider
from .legacystore import LegacyStoreProvider
from .registry import ProviderRegistry, build_registry

__all__ = [
    "AppNotFound",
    "DemoProvider",
    "InternetArchiveProvider",
    "LegacyStoreProvider",
    "Provider",
    "ProviderError",
    "ProviderRegistry",
    "ProviderUnavailable",
    "build_registry",
]
