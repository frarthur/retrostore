"""Live checks against real public archive endpoints.

Skipped by default (including in CI). Run explicitly with:

    RETROSTORE_LIVE_TESTS=1 pytest -m live tests/test_live_providers.py -q

These tests only read public metadata and small images; they never download IPA
binaries.
"""

from __future__ import annotations

import asyncio
import os

import pytest

from retrostore.config import Settings
from retrostore.db import SQLiteCache
from retrostore.providers.internetarchive import InternetArchiveProvider
from retrostore.providers.legacystore import LegacyStoreProvider

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(
        os.environ.get("RETROSTORE_LIVE_TESTS") != "1",
        reason="live network tests are disabled (set RETROSTORE_LIVE_TESTS=1)",
    ),
]


def test_live_legacy_store_search_detail_icon(tmp_path):
    async def scenario():
        settings = Settings(data_dir=tmp_path, providers=("legacystore",))
        cache = SQLiteCache(settings.db_path)
        provider = LegacyStoreProvider(cache, settings)
        try:
            result = await provider.search("doodle", 1, 10, True, "9.3.5", "iPad2,5")
            assert result.total > 0
            assert all(item.compatible is True for item in result.items)
            assert all("armv7" in item.architectures for item in result.items)
            assert all(item.source_url and item.download_url for item in result.items)
            record = await provider.get_app(result.items[0].id)
            assert record.title
            assert record.compatible is True
            assert "Legacy Store" in record.description
            icon = await provider.fetch_icon(record.id)
            assert icon is not None and icon[0][:4] == b"\x89PNG"
            if record.screenshots:
                shot = await provider.fetch_screenshot(record.id, 0)
                assert shot is not None and len(shot[0]) > 100
        finally:
            await provider.aclose()

    asyncio.run(scenario())


def test_live_internet_archive_listing_and_query(tmp_path):
    async def scenario():
        settings = Settings(data_dir=tmp_path, providers=("internetarchive",))
        cache = SQLiteCache(settings.db_path)
        provider = InternetArchiveProvider(cache, settings)
        try:
            curated = await provider.search("", 1, 5, False, "9.3.5", "iPad2,5")
            assert curated.total > 100
            assert len(curated.items) == 5
            assert curated.items[0].provider == "internetarchive"
            assert curated.items[0].source_url.startswith("https://archive.org/details/")
            assert curated.items[0].download_url.startswith("https://archive.org/download/")
            detail = await provider.get_app(curated.items[0].id)
            assert detail.title == curated.items[0].title
            query = await provider.search("plants vs zombies", 1, 5, False, "9.3.5", "iPad2,5")
            assert query.total > 0
            assert len(query.items) >= 1
            assert all(item.source_url.startswith("https://archive.org/") for item in query.items)
        finally:
            await provider.aclose()

    asyncio.run(scenario())
