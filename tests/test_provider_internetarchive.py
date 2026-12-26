"""Internet Archive provider tests with mocked advancedsearch/metadata responses."""

from __future__ import annotations

from urllib.parse import parse_qs

import httpx
import pytest

from retrostore.db import SQLiteCache
from retrostore.providers.base import AppNotFound, ProviderUnavailable
from retrostore.providers.internetarchive import (
    InternetArchiveProvider,
    decode_token,
    encode_token,
    min_ios_from_text,
    parse_ia_filename,
)
from tests.helpers import run

META_LEGACY = {
    "metadata": {
        "identifier": "legacyiosapparchive",
        "title": "Legacy iOS App Archive",
        "description": "A collection of old IPA files.",
    },
    "files": [
        {"name": "-v3.3.0--iOS5.0-(Clutch-1.4.6).ipa", "size": "8217448", "sha1": "a" * 40},
        {"name": "._hidden.ipa", "size": "10"},
        {"name": "__MACOSX/._junk.ipa", "size": "10"},
        {"name": "1Password-v4.3.2--iOS6.0-(Clutch-1.4.6).ipa", "size": "20739617", "sha1": "b" * 40},
        {"name": "Plants_vs__Zombies_1.9.9_ios_4.3.ipa", "size": "77265134", "sha1": "c" * 40},
        {"name": "readme.txt", "size": "100"},
    ],
}

META_MISC = {
    "metadata": {
        "identifier": "misc-32-bit-ios-ipas",
        "title": "Collection of 32-bit iOS ipas",
        "description": "Some 32-bit games.",
    },
    "files": [
        {"name": "AfterEarth 1.5.2.ipa", "size": "171771890", "sha1": "d" * 40},
        {"name": "ipas/Sub Folder/Game_v1.0_os43.ipa", "size": "5000000", "sha1": "e" * 40},
    ],
}

META_PVZ = {
    "metadata": {
        "identifier": "com_popcap_pvz_1.9.9",
        "title": "Plants vs. Zombies (1.9.9, iOS 4.3)",
        "description": "App Version: 1.9.9\nMinimum iOS Version: 4.3\nBundle ID: com.popcap.PvZ",
        "original_bundle_id": "com.popcap.PvZ",
    },
    "files": [
        {"name": "Plants_vs__Zombies_1.9.9_ios_4.3.ipa", "size": "77265134", "sha1": "1" * 40},
        {"name": "Plants_vs__Zombies_1.5_ios_3.0.ipa", "size": "50000000", "sha1": "2" * 40},
    ],
}

META_EMPTY = {
    "metadata": {"identifier": "com_empty", "title": "Empty item"},
    "files": [{"name": "notes.txt", "size": "12"}],
}


def make_handler(calls: list[httpx.Request]):
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        path = request.url.path
        if path == "/advancedsearch.php":
            params = request.url.params
            if "boom" in params.get("q", ""):
                return httpx.Response(503, json={"error": "unavailable"})
            if "plants" in params.get("q", ""):
                return httpx.Response(
                    200,
                    json={
                        "response": {
                            "numFound": 42,
                            "start": 0,
                            "docs": [
                                {"identifier": "com_popcap_pvz_1.9.9", "title": "Plants vs. Zombies"},
                                {"identifier": "com_empty", "title": "Empty item"},
                                {"identifier": "com_broken", "title": "Broken item"},
                            ],
                        }
                    },
                )
            return httpx.Response(200, json={"response": {"numFound": 0, "docs": []}})
        if path == "/metadata/legacyiosapparchive":
            return httpx.Response(200, json=META_LEGACY)
        if path == "/metadata/misc-32-bit-ios-ipas":
            return httpx.Response(200, json=META_MISC)
        if path == "/metadata/com_popcap_pvz_1.9.9":
            return httpx.Response(200, json=META_PVZ)
        if path == "/metadata/com_empty":
            return httpx.Response(200, json=META_EMPTY)
        if path == "/metadata/com_broken":
            return httpx.Response(500, text="broken")
        return httpx.Response(404, json={"error": "not found"})

    return handler


def setup_provider(make_settings, handler, **overrides):
    settings = make_settings(providers=("internetarchive",), **overrides)
    cache = SQLiteCache(settings.db_path)
    calls: list[httpx.Request] = []

    def wrapped(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return handler(request)

    client = httpx.AsyncClient(transport=httpx.MockTransport(wrapped), follow_redirects=True)
    provider = InternetArchiveProvider(cache, settings, client=client)
    return provider, calls


@pytest.mark.parametrize(
    "filename,title,version,min_ios",
    [
        ("1Password-v4.3.2--iOS6.0-(Clutch-1.4.6).ipa", "1Password", "4.3.2", "6.0"),
        ("Plants_vs__Zombies_1.9.9_ios_4.3.ipa", "Plants vs Zombies", "1.9.9", "4.3"),
        ("Subway Surfers v1.118 HS.ipa", "Subway Surfers", "1.118", None),
        ("2XL_Rally_HD_v1.1.1_os32.ipa", "2XL Rally HD", "1.1.1", "3.2"),
        ("AfterEarth 1.5.2.ipa", "AfterEarth", "1.5.2", None),
        ("com.qoooh.horror-iOS4.0-(Clutch-2.0.4).ipa", "com.qoooh.horror", None, "4.0"),
        ("Angry Birds Space HD 2.2.0.ipa", "Angry Birds Space HD", "2.2.0", None),
        ("Some Game (iPad).ipa", "Some Game", None, None),
        ("Plants-vs-Zombies-v1.9.13--iOS4.3-(Clutch-1.4.6).ipa", "Plants vs Zombies", "1.9.13", "4.3"),
        ("ipas/Sub Folder/Game_v1.0_os43.ipa", "Game", "1.0", "4.3"),
    ],
)
def test_parse_ia_filename(filename, title, version, min_ios):
    parsed = parse_ia_filename(filename)
    assert parsed == {"title": title, "version": version, "min_ios": min_ios}


def test_parse_ia_filename_fallbacks():
    assert parse_ia_filename("-v3.3.0--iOS5.0-(Clutch-1.4.6).ipa", "Legacy iOS App Archive")["title"] == "Legacy iOS App Archive"
    assert parse_ia_filename("-v3.3.0--iOS5.0-(Clutch-1.4.6).ipa")["title"] == "Application archivée"
    assert parse_ia_filename("Plants_vs__Zombies_1.9.9_ios_4.3.ipa", "Plants vs. Zombies (1.9.9, iOS 4.3)")["version"] == "1.9.9"


def test_min_ios_from_text():
    assert min_ios_from_text("Minimum iOS Version: 4.3") == "4.3"
    assert min_ios_from_text("Works on iOS 9.3.5 and later") == "9.3.5"
    assert min_ios_from_text("Requires iOS 7") == "7"
    assert min_ios_from_text("requires iOS 99") is None
    assert min_ios_from_text("no version here") is None


def test_token_roundtrip_and_validation():
    token = encode_token("legacyiosapparchive", "ipas/Sub Folder/Game_v1.0_os43.ipa")
    assert token.startswith("ia_")
    assert decode_token(token) == ("legacyiosapparchive", "ipas/Sub Folder/Game_v1.0_os43.ipa")
    for bad in ("", "nope", "ia_", "ia_!!!notbase64!!!", "ia_bm9uZXc"):
        assert decode_token(bad) is None
    # Valid base64 but invalid identifier / missing newline.
    assert decode_token("ia_" + "aGVsbG8=") is None
    assert decode_token("ia_" + "Li4vZXRjL3Bhc3N3ZApuYW1l") is None  # "../etc/passwd" identifier rejected


def test_curated_listing_is_paginated_and_cached(make_settings):
    calls: list[httpx.Request] = []
    provider, _ = setup_provider(make_settings, make_handler(calls))

    page1 = run(provider.search("", 1, 2, False, "9.3.5", "iPad2,5"))
    assert page1.total == 4
    assert page1.has_more is True
    assert [item.title for item in page1.items] == ["1Password", "Plants vs Zombies"]
    first = page1.items[0]
    assert first.provider == "internetarchive"
    assert first.version == "4.3.2"
    assert first.min_ios == "6.0"
    assert first.size == 20_739_617
    assert first.compatible is None
    assert first.installable is None
    assert first.architectures == []
    assert "à vérifier" in (first.compatibility_note or "")
    assert first.source_url == "https://archive.org/details/legacyiosapparchive"
    assert first.download_url == (
        "https://archive.org/download/legacyiosapparchive/1Password-v4.3.2--iOS6.0-%28Clutch-1.4.6%29.ipa"
    )
    assert first.icon_url == f"/api/apps/internetarchive/{first.id}/icon"
    assert first.screenshots == []
    assert "Internet Archive" in first.description

    page2 = run(provider.search("", 2, 2, False, "9.3.5", "iPad2,5"))
    assert [item.title for item in page2.items] == ["AfterEarth", "Game"]
    assert page2.has_more is False
    nested = page2.items[1]
    assert nested.download_url == "https://archive.org/download/misc-32-bit-ios-ipas/ipas/Sub%20Folder/Game_v1.0_os43.ipa"
    assert nested.min_ios == "4.3"
    assert page1.notes and "compatibilité" in page1.notes[0].lower()

    assert len(calls) == 2  # both curated metadata items, cached afterwards
    calls_before = len(calls)
    again = run(provider.search("   ", 1, 2, False, "9.3.5", "iPad2,5"))
    assert again.total == 4
    assert len(calls) == calls_before


def test_compatible_only_returns_note_without_network(make_settings):
    def forbidden(request):
        raise AssertionError("network must not be called")

    provider, calls = setup_provider(make_settings, forbidden)
    result = run(provider.search("plants", 1, 9, True, "9.3.5", "iPad2,5"))
    assert result.total == 0
    assert result.items == []
    assert result.notes and "Tous" in result.notes[0]
    assert calls == []


def test_query_search_uses_advancedsearch_and_metadata(make_settings):
    calls: list[httpx.Request] = []
    provider, _ = setup_provider(make_settings, make_handler(calls))
    result = run(provider.search("plants vs zombies", 1, 5, False, "9.3.5", "iPad2,5"))
    assert result.total == 42
    assert len(result.items) == 1
    assert result.has_more is True
    item = result.items[0]
    assert item.title == "Plants vs Zombies"
    assert item.version == "1.9.9"
    assert item.min_ios == "4.3"
    assert item.bundle_id == "com.popcap.PvZ"
    assert item.size == 77_265_134  # largest IPA of the item
    assert item.source_url == "https://archive.org/details/com_popcap_pvz_1.9.9"
    assert item.download_url.endswith("/Plants_vs__Zombies_1.9.9_ios_4.3.ipa")
    assert item.compatible is None
    assert any("inconnue" in note.lower() for note in result.notes)

    adv = [c for c in calls if c.url.path == "/advancedsearch.php"]
    assert len(adv) == 1
    params = adv[0].url.params
    q = params["q"]
    assert "collection:(ipaarchive)" in q
    assert "item_size:[100000 TO 4000000000]" in q
    assert 'title:"plants"' in q and 'title:"zombies"' in q
    assert params["page"] == "1"
    assert params["rows"] == "5"
    assert params["output"] == "json"
    assert params["sort[]"] == "downloads desc"
    fl = params.get_list("fl[]")
    assert "identifier" in fl and "title" in fl

    # Cached: advanced search and successful metadata are not requested again.
    adv_before = len(adv)
    pvz_before = len([c for c in calls if c.url.path == "/metadata/com_popcap_pvz_1.9.9"])
    second = run(provider.search("plants vs zombies", 1, 5, False, "9.3.5", "iPad2,5"))
    assert [i.id for i in second.items] == [item.id]
    assert len([c for c in calls if c.url.path == "/advancedsearch.php"]) == adv_before
    assert len([c for c in calls if c.url.path == "/metadata/com_popcap_pvz_1.9.9"]) == pvz_before


def test_query_is_sanitised_against_solr_injection(make_settings):
    calls: list[httpx.Request] = []
    provider, _ = setup_provider(make_settings, make_handler(calls))
    run(provider.search('plants") OR collection:*', 1, 5, False, "9.3.5", "iPad2,5"))
    adv = [c for c in calls if c.url.path == "/advancedsearch.php"]
    assert len(adv) == 1
    q = adv[0].url.params["q"]
    assert '") OR' not in q
    assert "collection:*" not in q
    assert q.startswith("collection:(ipaarchive) AND item_size:[")
    # Tokens are individually quoted.
    assert 'title:"plants"' in q


def test_advancedsearch_outage_raises_provider_unavailable(make_settings):
    calls: list[httpx.Request] = []
    provider, _ = setup_provider(make_settings, make_handler(calls))
    with pytest.raises(ProviderUnavailable) as excinfo:
        run(provider.search("boom", 1, 5, False, "9.3.5", "iPad2,5"))
    assert "HTTP 503" in excinfo.value.message


def test_curated_partial_outage_and_total_outage(make_settings, tmp_path):
    def partial(request):
        if request.url.path == "/metadata/legacyiosapparchive":
            return httpx.Response(200, json=META_LEGACY)
        return httpx.Response(500)

    provider, _ = setup_provider(make_settings, partial, data_dir=tmp_path / "partial")
    result = run(provider.search("", 1, 10, False, "9.3.5", "iPad2,5"))
    assert result.total == 2
    assert [i.title for i in result.items] == ["1Password", "Plants vs Zombies"]

    def all_down(request):
        raise httpx.ConnectError("offline", request=request)

    provider2, _ = setup_provider(make_settings, all_down, data_dir=tmp_path / "down")
    with pytest.raises(ProviderUnavailable):
        run(provider2.search("", 1, 10, False, "9.3.5", "iPad2,5"))


def test_get_app_roundtrip_and_errors(make_settings):
    calls: list[httpx.Request] = []
    provider, _ = setup_provider(make_settings, make_handler(calls))
    curated = run(provider.search("", 1, 10, False, "9.3.5", "iPad2,5"))
    nested = curated.items[-1]
    detail = run(provider.get_app(nested.id))
    assert detail.title == "Game"
    assert detail.version == "1.0"
    assert detail.download_url == nested.download_url
    assert detail.source_url == "https://archive.org/details/misc-32-bit-ios-ipas"
    assert detail.description.startswith("Some 32-bit games.")

    for bad in ("bad-id", "ia_", "ia_!!!", "ia_" + "bm90LWJhc2U2NA"):
        with pytest.raises(AppNotFound):
            run(provider.get_app(bad))

    missing_file = encode_token("legacyiosapparchive", "not-there.ipa")
    with pytest.raises(AppNotFound):
        run(provider.get_app(missing_file))

    missing_item = encode_token("unknown-item", "x.ipa")
    with pytest.raises(AppNotFound):
        run(provider.get_app(missing_item))


def test_fetch_icon_and_screenshot_return_none(make_settings):
    calls: list[httpx.Request] = []
    provider, _ = setup_provider(make_settings, make_handler(calls))
    assert run(provider.fetch_icon("anything")) is None
    assert run(provider.fetch_screenshot("anything", 0)) is None
