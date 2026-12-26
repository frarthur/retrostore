"""Legacy Store provider tests with mocked public API responses."""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from retrostore.db import SQLiteCache
from retrostore.providers.base import AppNotFound, ProviderUnavailable
from retrostore.providers.legacystore import LegacyStoreProvider
from tests.helpers import make_png, run

PNG = make_png(48, 48, "#ff6b3d")
ICON_URL = "https://legacystore.app/icon/abc123"


def raw_app(
    ipa_id: int = 1001,
    name: str = "Doodle Jump - BE WARNED: Insanely Addictive!",
    *,
    compatible: bool = True,
    architectures: list[str] | None = None,
    min_os: str = "6.0",
    reasons: list[str] | None = None,
    install_status: str = "installable",
    icon_url: str | None = ICON_URL,
    app_store_id: str = "123456",
) -> dict[str, Any]:
    archs = architectures if architectures is not None else ["armv7"]
    return {
        "bundle_id": "com.example.doodle",
        "name": name,
        "developer": "Lima Sky",
        "version": "3.16",
        "min_os": "6.0",
        "min_os_source": "plist",
        "size": 33_813_610,
        "md5": "a" * 32,
        "sha1": "b" * 40,
        "compat": {
            "compatible": compatible,
            "reasons": reasons or [],
            "architectures": archs,
            "armv7_code": None,
            "min_os": min_os,
            "min_os_source": "plist",
            "device_family": ["1"],
            "required_capabilities": ["armv7"],
            "install_status": install_status,
        },
        "ipa_id": ipa_id,
        "icon_url": icon_url,
        "download_url": f"https://legacystore.app/ipa/{ipa_id}",
        "app_url": f"https://legacystore.app/app/{app_store_id}",
    }


COPY = {
    "ipa_id": "1001",
    "filename": "Doodle Jump 3.16.ipa",
    "size": 33_813_610,
    "available": True,
    "version": "3.16",
    "app_store_id": "123456",
    "bundle_id": "com.example.doodle",
    "binary": {"install_status": "installable", "architectures": ["armv7"]},
    "download_url": "https://legacystore.app/ipa/1001",
}

APP_DETAIL = {
    "app_store_id": "123456",
    "bundle_id": "com.example.doodle",
    "name": "Doodle Jump - BE WARNED: Insanely Addictive!",
    "display_name": "DoodleJump",
    "developer": "Lima Sky",
    "genre": "Games",
    "original_release_date": "2009-03-27T02:01:56.000Z",
    "version_count": 100,
    "versions": [],
}

SHOTS = {
    "data": [
        {"version": "9.0", "captured_at": "2020-01-01T00:00:00Z", "shots": [{"url": "https://legacystore.app/screen/new"}]},
        {
            "version": "3.16",
            "captured_at": "2013-01-01T00:00:00Z",
            "shots": [
                {"url": "https://legacystore.app/screen/old1"},
                {"url": "https://legacystore.app/screen/old2"},
            ],
        },
    ],
    "total": 2,
    "next_url": None,
}


def setup_provider(make_settings, handler, **setting_overrides):
    settings = make_settings(providers=("legacystore",), **setting_overrides)
    cache = SQLiteCache(settings.db_path)
    calls: list[httpx.Request] = []

    def wrapped(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return handler(request)

    client = httpx.AsyncClient(transport=httpx.MockTransport(wrapped), follow_redirects=True)
    provider = LegacyStoreProvider(cache, settings, client=client)
    return provider, calls


def default_handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    params = request.url.params
    if path == "/api/emulator/apps":
        if "ipa_id" in params:
            ipa_id = params["ipa_id"]
            if ipa_id == "1001":
                return httpx.Response(200, json={"apps": [raw_app()], "target": {"model": "iPad2,5"}})
            if ipa_id == "2002":
                return httpx.Response(
                    200,
                    json={
                        "apps": [
                            raw_app(
                                2002,
                                "Néon Rush HD",
                                compatible=False,
                                architectures=["arm64"],
                                min_os="12.0",
                                reasons=["requires_ios_12.0", "no_armv7_slice"],
                                install_status="encrypted",
                            )
                        ]
                    },
                )
            return httpx.Response(404, json={"error": {"code": "not_found", "message": "no such copy"}})
        q = params.get("q", "")
        if q == "doodle":
            return httpx.Response(200, json={"apps": [raw_app(1001), raw_app(1002, "Doodle Jump HD")], "target": {}})
        if q == "empty":
            return httpx.Response(200, json={"apps": [], "target": {}})
        return httpx.Response(200, json={"apps": [raw_app(1001), raw_app(1002, "Doodle Jump HD"), raw_app(1003, "Doodle Jump Free")], "target": {}})

    if path == "/api/v1/copies/1001":
        return httpx.Response(200, json=COPY)
    if path == "/api/v1/apps/123456":
        return httpx.Response(200, json=APP_DETAIL)
    if path == "/api/v1/apps/123456/screenshots":
        return httpx.Response(200, json=SHOTS)
    if path == "/icon/abc123":
        return httpx.Response(200, content=PNG, headers={"content-type": "image/png"})
    if path in ("/screen/old1", "/screen/old2"):
        return httpx.Response(200, content=PNG, headers={"content-type": "image/png"})
    return httpx.Response(404, json={"error": {"code": "not_found"}})


def test_search_normalises_schema(make_settings):
    provider, calls = setup_provider(make_settings, default_handler)
    result = run(provider.search("doodle", 1, 10, True, "9.3.5", "iPad2,5"))
    assert result.total == 2
    assert result.has_more is False
    assert len(result.items) == 2
    item = result.items[0]
    assert item.id == "1001"
    assert item.provider == "legacystore"
    assert item.title == "Doodle Jump - BE WARNED: Insanely Addictive!"
    assert item.developer == "Lima Sky"
    assert item.bundle_id == "com.example.doodle"
    assert item.version == "3.16"
    assert item.size == 33_813_610
    assert item.min_ios == "6.0"
    assert item.architectures == ["armv7"]
    assert item.compatible is True
    assert item.installable is True
    assert "Compatible iOS 9.3.5 32 bits" in (item.compatibility_note or "")
    assert item.icon_url == "/api/apps/legacystore/1001/icon"
    assert item.screenshots == []
    assert item.source_url == "https://legacystore.app/app/123456"
    assert item.download_url == "https://legacystore.app/ipa/1001"
    assert item.remote_icon_url == ICON_URL
    assert "Legacy Store" in item.description
    # Internal fields must not leak into public serialisation.
    dumped = item.model_dump()
    assert "download_url" not in dumped
    assert "remote_icon_url" not in dumped
    assert "extra" not in dumped

    assert len(calls) == 1
    params = calls[0].url.params
    assert params["device"] == "iPad2,5"
    assert params["os"] == "9.3.5"
    assert params["limit"] == "50"
    assert params["q"] == "doodle"


def test_search_pagination_and_cache(make_settings):
    provider, calls = setup_provider(make_settings, default_handler)
    page1 = run(provider.search("", 1, 2, True, "9.3.5", "iPad2,5"))
    assert page1.total == 3
    assert [i.id for i in page1.items] == ["1001", "1002"]
    assert page1.has_more is True
    page2 = run(provider.search("", 2, 2, True, "9.3.5", "iPad2,5"))
    assert [i.id for i in page2.items] == ["1003"]
    assert page2.has_more is False
    page3 = run(provider.search("", 3, 2, True, "9.3.5", "iPad2,5"))
    assert page3.items == []
    assert page3.has_more is False
    assert len(calls) == 1  # cached emulator response
    run(provider.search("doodle", 1, 10, True, "9.3.5", "iPad2,5"))
    assert len(calls) == 2  # different query -> new request


def test_search_caps_at_50_and_exposes_note(make_settings):
    def handler(request):
        if request.url.path == "/api/emulator/apps":
            apps = [raw_app(1000 + i, f"App {i}") for i in range(50)]
            return httpx.Response(200, json={"apps": apps})
        return httpx.Response(404)

    provider, _ = setup_provider(make_settings, handler)
    result = run(provider.search("", 1, 10, True, "9.3.5", "iPad2,5"))
    assert result.total == 50
    assert result.has_more is True
    assert any("50 résultats" in note for note in result.notes)


def test_incompatible_raw_records_are_filtered_and_explained(make_settings):
    def handler(request):
        encrypted = raw_app(
            2002,
            "Néon Rush HD",
            compatible=False,
            architectures=["arm64"],
            min_os="12.0",
            reasons=["requires_ios_12.0", "no_armv7_slice", "encrypted"],
            install_status="encrypted",
        )
        return httpx.Response(200, json={"apps": [raw_app(1001), encrypted]})

    provider, _ = setup_provider(make_settings, handler)
    filtered = run(provider.search("", 1, 10, True, "9.3.5", "iPad2,5"))
    assert [i.id for i in filtered.items] == ["1001"]

    everything = run(provider.search("", 1, 10, False, "9.3.5", "iPad2,5"))
    assert [i.id for i in everything.items] == ["1001", "2002"]
    bad = everything.items[1]
    assert bad.compatible is False
    assert bad.installable is False
    note = bad.compatibility_note or ""
    assert "Incompatible" in note
    assert "iOS 12.0" in note
    assert "tranche armv7 absente" in note
    assert "chiffrée" in note


def test_safe_device_and_ios_fallbacks(make_settings):
    provider, calls = setup_provider(make_settings, default_handler)
    run(provider.search("doodle", 1, 10, True, "pas-une-version", "hack;rm -rf"))
    params = calls[0].url.params
    assert params["device"] == "iPad2,5"
    assert params["os"] == "9.3.5"


def test_get_app_enriches_detail_and_picks_version_screenshots(make_settings):
    provider, calls = setup_provider(make_settings, default_handler)
    record = run(provider.get_app("1001"))
    assert record.title == "Doodle Jump - BE WARNED: Insanely Addictive!"  # emulator title kept
    assert record.genre == "Games"
    assert record.developer == "Lima Sky"
    assert record.compatible is True
    assert record.remote_screenshots == ["https://legacystore.app/screen/old1", "https://legacystore.app/screen/old2"]
    assert record.screenshots == [
        "/api/apps/legacystore/1001/screenshot/0",
        "/api/apps/legacystore/1001/screenshot/1",
    ]
    assert "est un jeu" in record.description
    assert "2009" in record.description
    assert "Copie archivée" in record.description
    assert "2 capture(s)" in record.description
    paths = [c.url.path for c in calls]
    assert "/api/emulator/apps" in paths
    assert "/api/v1/copies/1001" in paths
    assert "/api/v1/apps/123456" in paths
    assert "/api/v1/apps/123456/screenshots" in paths
    # Second call is served from the SQLite cache.
    before = len(calls)
    again = run(provider.get_app("1001"))
    assert again.screenshots == record.screenshots
    assert len(calls) == before


def test_get_app_encrypted_with_optional_enrichment_failures(make_settings):
    def handler(request):
        path = request.url.path
        if path == "/api/emulator/apps":
            encrypted = raw_app(
                2002,
                "Néon Rush HD",
                compatible=False,
                architectures=["arm64"],
                min_os="12.0",
                reasons=["no_armv7_slice", "encrypted"],
                install_status="encrypted",
            )
            return httpx.Response(200, json={"apps": [encrypted]})
        if path == "/api/v1/copies/2002":
            return httpx.Response(404)
        return httpx.Response(500)

    provider, _ = setup_provider(make_settings, handler)
    record = run(provider.get_app("2002"))
    assert record.compatible is False
    assert record.installable is False
    assert "chiffrée" in (record.compatibility_note or "")
    assert "FairPlay" in record.description
    assert record.screenshots == []


def test_get_app_invalid_id_and_missing_copy(make_settings):
    provider, calls = setup_provider(make_settings, default_handler)
    with pytest.raises(AppNotFound):
        run(provider.get_app("not-a-number"))
    assert calls == []
    with pytest.raises(AppNotFound):
        run(provider.get_app("9999"))
    assert len(calls) == 1


def test_fetch_icon_and_screenshots(make_settings, tmp_path):
    provider, calls = setup_provider(make_settings, default_handler)
    icon = run(provider.fetch_icon("1001"))
    assert icon == (PNG, "image/png")
    shot = run(provider.fetch_screenshot("1001", 1))
    assert shot == (PNG, "image/png")
    assert run(provider.fetch_screenshot("1001", 5)) is None
    assert run(provider.fetch_screenshot("1001", -1)) is None

    def no_icon_handler(request):
        if request.url.path == "/api/emulator/apps":
            return httpx.Response(200, json={"apps": [raw_app(1001, icon_url=None)]})
        return httpx.Response(404)

    provider2, _ = setup_provider(make_settings, no_icon_handler, data_dir=tmp_path / "noicon")
    assert run(provider2.fetch_icon("1001")) is None


def test_http_errors_and_timeouts_become_provider_unavailable(make_settings, tmp_path):
    def error_handler(request):
        if request.url.path == "/api/emulator/apps":
            return httpx.Response(503, json={"error": "down"})
        return httpx.Response(404)

    provider, _ = setup_provider(make_settings, error_handler)
    with pytest.raises(ProviderUnavailable) as excinfo:
        run(provider.search("doodle", 1, 10, True, "9.3.5", "iPad2,5"))
    assert "HTTP 503" in excinfo.value.message

    def timeout_handler(request):
        raise httpx.ReadTimeout("simulated timeout", request=request)

    provider2, _ = setup_provider(make_settings, timeout_handler, data_dir=tmp_path / "timeout")
    with pytest.raises(ProviderUnavailable) as excinfo2:
        run(provider2.search("doodle", 1, 10, True, "9.3.5", "iPad2,5"))
    assert "délai dépassé" in excinfo2.value.message

    # Malformed JSON is reported cleanly too.
    def bad_json(request):
        return httpx.Response(200, content=b"<html>not json</html>", headers={"content-type": "text/html"})

    provider3, _ = setup_provider(make_settings, bad_json, data_dir=tmp_path / "badjson")
    with pytest.raises(ProviderUnavailable):
        run(provider3.search("x", 1, 10, True, "9.3.5", "iPad2,5"))
