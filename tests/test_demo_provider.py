"""Demo provider tests: offline catalogue, generated assets, synthetic IPA."""

from __future__ import annotations

from pathlib import Path

import pytest

from retrostore.db import SQLiteCache
from retrostore.ipa import inspect_ipa
from retrostore.pngtools import png_dimensions
from retrostore.providers.base import AppNotFound
from retrostore.providers.demo import DemoProvider
from tests.helpers import run


def make_provider(settings) -> DemoProvider:
    return DemoProvider(SQLiteCache(settings.db_path), settings)


def test_demo_catalogue_counts_and_compatibility(settings):
    provider = make_provider(settings)
    result = run(provider.search("", 1, 50, True, "9.3.5", "iPad2,5"))
    assert result.total == 11
    assert result.has_more is False
    assert all(item.compatible is True for item in result.items)
    assert all(item.provider == "demo" for item in result.items)
    assert all(item.installable is True for item in result.items)

    everything = run(provider.search("", 1, 50, False, "9.3.5", "iPad2,5"))
    assert everything.total == 12
    incompatible = [item for item in everything.items if item.compatible is False]
    assert [item.id for item in incompatible] == ["neon-rush-hd"]
    assert incompatible[0].architectures == ["arm64"]
    assert incompatible[0].min_ios == "12.0"
    assert incompatible[0].installable is False
    assert "armv7" in (incompatible[0].compatibility_note or "")


def test_demo_search_is_accent_insensitive_and_scoped(settings):
    provider = make_provider(settings)
    result = run(provider.search("meteo", 1, 50, True, "9.3.5", "iPad2,5"))
    assert [item.id for item in result.items] == ["meteo-retro"]

    result = run(provider.search("ARCADE", 1, 50, True, "9.3.5", "iPad2,5"))
    assert [item.id for item in result.items] == ["galaxie-shooter"]

    result = run(provider.search("jeu", 1, 50, True, "9.3.5", "iPad2,5"))
    assert result.total >= 3
    assert "neon-rush-hd" not in [item.id for item in result.items]

    missing = run(provider.search("application-qui-nexiste-pas", 1, 50, True, "9.3.5", "iPad2,5"))
    assert missing.total == 0
    assert missing.items == []


def test_demo_pagination(settings):
    provider = make_provider(settings)
    page1 = run(provider.search("", 1, 4, True, "9.3.5", "iPad2,5"))
    page2 = run(provider.search("", 2, 4, True, "9.3.5", "iPad2,5"))
    page3 = run(provider.search("", 3, 4, True, "9.3.5", "iPad2,5"))
    ids = [item.id for item in page1.items + page2.items + page3.items]
    assert len(ids) == 11
    assert len(set(ids)) == 11
    assert page1.has_more is True and page2.has_more is True and page3.has_more is False


def test_demo_detail_and_unknown_id(settings):
    provider = make_provider(settings)
    record = run(provider.get_app("pixel-quest"))
    assert record.title == "Pixel Quest"
    assert record.developer == "Atelier 8 Bits"
    assert record.bundle_id == "fr.retrostore.demo.pixelquest"
    assert record.version == "1.4.2"
    assert record.icon_url == "/api/apps/demo/pixel-quest/icon"
    assert record.screenshots == [
        "/api/apps/demo/pixel-quest/screenshot/0",
        "/api/apps/demo/pixel-quest/screenshot/1",
    ]
    assert record.size > 1000
    assert "jeu de rôle" in record.description.lower()
    assert record.source_url is None
    with pytest.raises(AppNotFound):
        run(provider.get_app("does-not-exist"))


def test_demo_assets_are_generated_pngs(settings):
    provider = make_provider(settings)
    icon, content_type = run(provider.fetch_icon("cassette-deck"))
    assert content_type == "image/png"
    assert png_dimensions(icon) == (192, 192)

    shot0 = run(provider.fetch_screenshot("cassette-deck", 0))
    shot1 = run(provider.fetch_screenshot("cassette-deck", 1))
    assert shot0 is not None and shot1 is not None
    assert png_dimensions(shot0[0]) == (320, 568)
    assert shot0[0] != shot1[0]
    assert run(provider.fetch_screenshot("cassette-deck", 2)) is None
    assert run(provider.fetch_icon("unknown")) is None


def test_demo_synthetic_ipa_is_valid_and_compatible(settings, tmp_path: Path):
    provider = make_provider(settings)
    record = run(provider.get_app("pixel-quest"))
    destination = tmp_path / "pixel.ipa"
    written = provider.materialize_ipa("pixel-quest", destination)
    assert written == destination.stat().st_size == record.size
    assert destination.read_bytes()[:2] == b"PK"

    inspection = inspect_ipa(destination)
    assert inspection.bundle_id == "fr.retrostore.demo.pixelquest"
    assert inspection.display_name == "Pixel Quest"
    assert inspection.version == "1.4.2"
    assert inspection.min_ios == "5.1.1"
    assert inspection.architectures == ["armv7"]
    assert inspection.is_compatible("9.3.5") is True
    assert inspection.icon_bytes is not None
    assert png_dimensions(inspection.icon_bytes) == (192, 192)

    # Deterministic output.
    again = tmp_path / "pixel2.ipa"
    provider.materialize_ipa("pixel-quest", again)
    assert again.read_bytes() == destination.read_bytes()


def test_demo_incompatible_ipa_detected_by_inspector(settings, tmp_path: Path):
    provider = make_provider(settings)
    destination = tmp_path / "neon.ipa"
    provider.materialize_ipa("neon-rush-hd", destination)
    inspection = inspect_ipa(destination)
    assert inspection.architectures == ["arm64"]
    assert inspection.min_ios == "12.0"
    assert inspection.is_compatible("9.3.5") is False


def test_demo_static_assets_exist(settings):
    static = settings.static_dir
    assert (static / "demo" / "icons" / "pixel-quest.png").is_file()
    assert (static / "demo" / "screens" / "pixel-quest-1.png").is_file()
    assert png_dimensions((static / "img" / "apple-touch-icon.png").read_bytes()) == (180, 180)
    assert png_dimensions((static / "img" / "placeholder.png").read_bytes()) == (192, 192)
