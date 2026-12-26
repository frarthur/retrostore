"""FastAPI endpoint tests using TestClient, Demo provider and fake providers."""

from __future__ import annotations

import time
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient

from retrostore import __version__
from retrostore.api import create_app
from retrostore.db import SQLiteCache
from retrostore.devices.base import DeviceOfflineError
from retrostore.devices.manager import DeviceManager
from retrostore.devices.mock import MockDeviceBackend
from retrostore.pngtools import png_dimensions
from retrostore.providers.base import ProviderUnavailable
from retrostore.providers.demo import DemoProvider
from retrostore.providers.registry import ProviderRegistry
from tests.conftest import wait_job
from tests.helpers import StaticProvider, StubSSHBackend, make_record, provider_info


@contextmanager
def running_app(make_settings, *, extra_providers=None, device_manager=None, http_transport=None, **setting_overrides):
    settings = make_settings(providers=("demo",), **setting_overrides)
    cache = SQLiteCache(settings.db_path)
    providers = [DemoProvider(cache, settings)]
    if callable(extra_providers):
        providers.extend(extra_providers(cache, settings))
    elif extra_providers:
        providers.extend(extra_providers)
    registry = ProviderRegistry(providers, cache)
    if device_manager is None:
        device_manager = DeviceManager(
            settings,
            mock_backend_factory=lambda config: MockDeviceBackend(
                mode=settings.mock_mode, delay_ms=settings.mock_delay_ms, target_ios=settings.target_ios
            ),
        )
    app = create_app(settings, registry=registry, device_manager=device_manager, http_transport=http_transport)
    with TestClient(app) as client:
        yield client, settings, registry, device_manager, cache


def test_health_providers_and_static_frontend(make_settings):
    with running_app(make_settings) as (client, settings, registry, dm, cache):
        health = client.get("/api/health")
        assert health.status_code == 200
        body = health.json()
        assert body["status"] == "ok"
        assert body["name"] == "RetroStore"
        assert body["version"] == __version__
        assert body["providers"] == ["demo"]
        assert body["active_jobs"] == 0
        assert body["device_backend"] == "mock"
        assert body["target_ios"] == "9.3.5"
        assert health.headers["cache-control"] == "no-store"
        assert health.headers["x-content-type-options"] == "nosniff"

        providers = client.get("/api/providers").json()
        assert providers["target_ios"] == "9.3.5"
        assert providers["default_device_model"] == "iPad2,5"
        assert [p["id"] for p in providers["providers"]] == ["demo"]
        assert providers["providers"][0]["offline"] is True
        assert providers["providers"][0]["bundled"] is True

        index = client.get("/")
        assert index.status_code == 200
        assert "text/html" in index.headers["content-type"]
        assert 'lang="fr"' in index.text
        assert "apple-mobile-web-app-capable" in index.text
        assert "apple-touch-icon" in index.text
        assert "/static/app.js" in index.text
        assert index.headers["cache-control"] == "no-store"

        assert client.get("/static/app.js").status_code == 200
        assert client.get("/static/style.css").status_code == 200
        manifest = client.get("/static/manifest.webmanifest")
        assert manifest.status_code == 200
        assert manifest.json()["display"] == "standalone"
        favicon = client.get("/favicon.ico")
        assert favicon.status_code == 200 and favicon.headers["content-type"] == "image/png"
        placeholder = client.get("/static/img/placeholder.png")
        assert placeholder.status_code == 200
        assert placeholder.content[:8] == b"\x89PNG\r\n\x1a\n"

        openapi = client.get("/api/openapi.json")
        assert openapi.status_code == 200
        assert "/api/search" in openapi.json()["paths"]
        assert client.get("/docs").status_code == 404
        assert client.get("/api/does-not-exist").status_code == 404


def test_demo_search_defaults_pagination_and_filters(make_settings):
    with running_app(make_settings) as (client, *_):
        default = client.get("/api/search")
        assert default.status_code == 200
        data = default.json()
        assert data["provider"] == "all"
        assert data["total"] == 11
        assert len(data["results"]) == 11
        assert data["has_more"] is False
        assert data["target_ios"] == "9.3.5"
        assert data["device_model"] == "iPad2,5"
        assert data["errors"] == []
        assert all(item["compatible"] is True for item in data["results"])
        assert data["notes"] == []  # only the Demo provider is registered in this test
        first = data["results"][0]
        assert first["provider"] == "demo"
        assert first["title"] == "Pixel Quest"
        assert first["icon_url"] == "/api/apps/demo/pixel-quest/icon"
        # Internal fields must never leak through the API.
        for hidden in ("download_url", "remote_icon_url", "remote_screenshots", "extra"):
            assert hidden not in first

        page1 = client.get("/api/search", params={"provider": "demo", "compatible": 0, "per_page": 4, "page": 1}).json()
        page2 = client.get("/api/search", params={"provider": "demo", "compatible": 0, "per_page": 4, "page": 2}).json()
        page3 = client.get("/api/search", params={"provider": "demo", "compatible": 0, "per_page": 4, "page": 3}).json()
        assert page1["total"] == 12
        assert page1["has_more"] is True and page2["has_more"] is True and page3["has_more"] is False
        ids = [x["id"] for x in page1["results"] + page2["results"] + page3["results"]]
        assert len(ids) == 12 and len(set(ids)) == 12
        assert "neon-rush-hd" in ids

        filtered = client.get("/api/search", params={"provider": "demo", "compatible": 1, "per_page": 50}).json()
        assert "neon-rush-hd" not in [x["id"] for x in filtered["results"]]

        search = client.get("/api/search", params={"provider": "demo", "q": "meteo"}).json()
        assert search["total"] == 1
        assert search["results"][0]["id"] == "meteo-retro"
        assert search["query"] == "meteo"

        empty = client.get("/api/search", params={"provider": "demo", "q": "introuvable-xyz"}).json()
        assert empty["total"] == 0 and empty["results"] == [] and empty["has_more"] is False

        assert client.get("/api/search", params={"provider": "unknown"}).status_code == 404


def test_aggregate_search_merges_round_robin_and_reports_partial_failures(make_settings):
    def build_extra(cache, settings):
        alpha_info = provider_info("alpha", "Alpha Archive")
        alpha = StaticProvider(
            cache,
            settings,
            alpha_info,
            [
                make_record("a1", "alpha", "Alpha One", download_url="demo://a1"),
                make_record("a2", "alpha", "Alpha Two", download_url="demo://a2"),
            ],
        )
        failing = StaticProvider(cache, settings, provider_info("failing", "Fail Store"), fail_search=True)
        unverified = StaticProvider(
            cache,
            settings,
            provider_info("unverified", "Unverified Archive", supports_filter=False),
            [make_record("u1", "unverified", "Unknown Compat", compatible=None, download_url="demo://u1")],
        )
        return [alpha, failing, unverified]

    with running_app(make_settings, extra_providers=build_extra) as (client, settings, registry, dm, cache):
        # compatible=1: unverified provider is skipped without any call.
        response = client.get("/api/search", params={"per_page": 2, "compatible": 1})
        assert response.status_code == 200
        data = response.json()
        assert data["providers_used"] == ["demo", "alpha"]
        assert [r["provider"] for r in data["results"]] == ["demo", "alpha", "demo", "alpha"]
        assert data["total"] == 13  # demo 11 + alpha 2
        assert data["has_more"] is True
        assert len(data["errors"]) == 1
        assert data["errors"][0]["provider"] == "failing"
        assert data["errors"][0]["code"] == "provider_unavailable"
        assert "panne" in data["errors"][0]["message"]
        assert any("Unverified Archive ignoré" in note for note in data["notes"])
        assert registry.get("unverified").search_calls == []

        # compatible=0: unverified provider is included; its unknown record is visible.
        data2 = client.get("/api/search", params={"per_page": 3, "compatible": 0, "q": ""}).json()
        assert data2["providers_used"] == ["demo", "alpha", "unverified"]
        all_ids = [r["id"] for r in data2["results"]]
        assert "u1" in all_ids
        assert data2["total"] == 12 + 2 + 1  # demo (all) + alpha + unverified
        assert len(registry.get("unverified").search_calls) == 1
        assert len(data2["errors"]) == 1

        # A single failing provider returns 502 with its French message.
        failed = client.get("/api/search", params={"provider": "failing"})
        assert failed.status_code == 502
        assert "panne" in failed.json()["detail"]
        assert client.get("/api/search", params={"provider": "nope"}).status_code == 404


def test_app_detail_and_media_endpoints(make_settings):
    def build_extra(cache, settings):
        failing = StaticProvider(cache, settings, provider_info("failing", "Fail Store"), fail_get=True)
        unknown = make_record("u1", "unverified", "Unknown Compat", compatible=None)
        unknown.screenshots = []
        unverified = StaticProvider(
            cache,
            settings,
            provider_info("unverified", "Unverified", supports_filter=False),
            [unknown],
        )
        return [failing, unverified]

    with running_app(make_settings, extra_providers=build_extra) as (client, *_):
        detail = client.get("/api/apps/demo/pixel-quest")
        assert detail.status_code == 200
        app = detail.json()
        assert app["title"] == "Pixel Quest"
        assert app["provider"] == "demo"
        assert app["compatible"] is True
        assert app["architectures"] == ["armv7"]
        assert app["screenshots"] == [
            "/api/apps/demo/pixel-quest/screenshot/0",
            "/api/apps/demo/pixel-quest/screenshot/1",
        ]
        assert "jeu de rôle" in app["description"].lower()
        assert "download_url" not in app

        assert client.get("/api/apps/demo/unknown").status_code == 404
        assert client.get("/api/apps/nope/pixel-quest").status_code == 404
        failed = client.get("/api/apps/failing/x")
        assert failed.status_code == 502
        assert "ne répond pas" in failed.json()["detail"]

        icon = client.get("/api/apps/demo/pixel-quest/icon")
        assert icon.status_code == 200
        assert icon.headers["content-type"] == "image/png"
        assert png_dimensions(icon.content) == (192, 192)

        # Unknown app icons gracefully fall back to the local placeholder.
        placeholder = client.get("/api/apps/demo/no-such-app/icon")
        assert placeholder.status_code == 200
        assert placeholder.headers["content-type"] == "image/png"
        assert png_dimensions(placeholder.content) == (192, 192)

        unknown_compat = client.get("/api/apps/unverified/u1")
        assert unknown_compat.status_code == 200
        assert unknown_compat.json()["compatible"] is None
        assert unknown_compat.json()["screenshots"] == []
        assert client.get("/api/apps/unverified/u1/screenshot/0").status_code == 404

        shot = client.get("/api/apps/demo/pixel-quest/screenshot/0")
        assert shot.status_code == 200
        assert shot.headers["content-type"] == "image/png"
        assert png_dimensions(shot.content) == (320, 568)
        assert client.get("/api/apps/demo/pixel-quest/screenshot/2").status_code == 404
        assert client.get("/api/apps/demo/pixel-quest/screenshot/-1").status_code == 404


def test_install_flow_jobs_and_incompatibilities(make_settings):
    with running_app(make_settings) as (client, settings, registry, dm, cache):
        started = client.post("/api/install", json={"provider": "demo", "app_id": "pixel-quest"})
        assert started.status_code == 202
        payload = started.json()
        assert payload["deduplicated"] is False
        job = payload["job"]
        assert job["status"] == "queued"
        assert job["progress"] == 0
        assert job["app_title"] == "Pixel Quest"
        assert job["app_icon_url"] == "/api/apps/demo/pixel-quest/icon"
        job_id = job["job_id"]

        final = wait_job(client, job_id)
        assert final["status"] == "completed"
        assert final["progress"] == 100
        assert final["inspection"]["architectures"] == ["armv7"]
        assert final["result"]["status"] == "installed"
        assert final["result"]["device_backend"] == "mock"
        assert final["error"] is None

        listed = client.get("/api/jobs").json()
        assert listed["active"] == 0
        assert [j["job_id"] for j in listed["jobs"]] == [job_id]
        assert client.get(f"/api/jobs/{job_id}").json()["status"] == "completed"

        # Incompatible app: immediate 409 with a clear French explanation.
        rejected = client.post("/api/install", json={"provider": "demo", "app_id": "neon-rush-hd"})
        assert rejected.status_code == 409
        assert "armv7" in rejected.json()["detail"]
        assert "iOS 9.3.5" in rejected.json()["detail"]

        assert client.post("/api/install", json={"provider": "demo", "app_id": "missing"}).status_code == 404
        assert client.post("/api/install", json={"provider": "nope", "app_id": "x"}).status_code == 404
        assert client.post("/api/install", json={"provider": "demo"}).status_code == 422
        assert client.get("/api/jobs/nope").status_code == 404
        assert client.post("/api/jobs/nope/cancel").status_code == 404
        assert len(client.get("/api/jobs").json()["jobs"]) == 1


def test_install_dedup_cancel_and_queue_endpoints(make_settings):
    with running_app(make_settings, mock_delay_ms=260) as (client, *_):
        first = client.post("/api/install", json={"provider": "demo", "app_id": "pixel-quest"}).json()
        job1_id = first["job"]["job_id"]
        duplicate = client.post("/api/install", json={"provider": "demo", "app_id": "pixel-quest"})
        assert duplicate.status_code == 202
        assert duplicate.json()["deduplicated"] is True
        assert duplicate.json()["job"]["job_id"] == job1_id

        second = client.post("/api/install", json={"provider": "demo", "app_id": "cassette-deck"}).json()
        job2_id = second["job"]["job_id"]
        assert second["deduplicated"] is False

        deadline = time.monotonic() + 4.0
        while time.monotonic() < deadline:
            state1 = client.get(f"/api/jobs/{job1_id}").json()
            state2 = client.get(f"/api/jobs/{job2_id}").json()
            if state1["status"] == "transferring":
                break
            time.sleep(0.01)
        assert state1["status"] == "transferring"
        assert state1["can_cancel"] is True
        assert state2["status"] == "queued"

        cancelled2 = client.post(f"/api/jobs/{job2_id}/cancel")
        assert cancelled2.status_code == 200
        assert cancelled2.json()["status"] == "cancelled"
        assert cancelled2.json()["cancel_requested"] is True
        assert "avant démarrage" in cancelled2.json()["message"]

        cancelled1 = client.post(f"/api/jobs/{job1_id}/cancel")
        assert cancelled1.status_code == 200
        assert cancelled1.json()["cancel_requested"] is True
        final1 = wait_job(client, job1_id)
        assert final1["status"] == "cancelled"
        assert final1["result"] is None
        # Cancelling an already-finished job is a harmless no-op.
        noop = client.post(f"/api/jobs/{job1_id}/cancel")
        assert noop.status_code == 200
        assert noop.json()["status"] == "cancelled"
        assert client.get("/api/jobs").json()["active"] == 0


def test_device_config_status_and_test_endpoints(make_settings):
    settings = make_settings()
    stubs: list[StubSSHBackend] = []

    def ssh_factory(config):
        stub = StubSSHBackend(config, state="ready")
        stubs.append(stub)
        return stub

    dm = DeviceManager(settings, ssh_backend_factory=ssh_factory)
    with running_app(make_settings, device_manager=dm) as (client, *_):
        config = client.get("/api/device/config")
        assert config.status_code == 200
        cfg = config.json()
        assert cfg["backend"] == "mock"
        assert cfg["has_password"] is True
        assert "password" not in cfg
        assert "alpine" not in str(cfg)
        assert "ssh-rsa" in cfg["default_ssh_options"]

        status = client.get("/api/device/status")
        assert status.status_code == 200
        assert status.json()["backend"] == "mock"
        assert status.json()["state"] == "ready"

        # Validation errors.
        assert client.put("/api/device/config", json={"backend": "ssh", "host": "  ", "username": "root"}).status_code == 400
        assert client.put("/api/device/config", json={"backend": "ssh", "host": "192.168.1.50", "port": 0, "username": "root"}).status_code == 422
        assert client.put("/api/device/config", json={"backend": "ssh", "host": "192.168.1.50", "username": ""}).status_code == 422
        assert client.post("/api/device/test", json={"backend": "ssh", "host": "", "username": "root"}).status_code == 400

        # Save real SSH settings with a secret; it must never be returned.
        saved = client.put(
            "/api/device/config",
            json={"backend": "ssh", "host": " 192.168.1.50 ", "port": 2222, "username": "root", "password": "s3cret"},
        )
        assert saved.status_code == 200
        saved_body = saved.json()
        assert saved_body["backend"] == "ssh"
        assert saved_body["host"] == "192.168.1.50"
        assert saved_body["port"] == 2222
        assert saved_body["has_password"] is True
        assert "s3cret" not in str(saved_body)
        assert "s3cret" not in client.get("/api/device/config").text

        probe = client.get("/api/device/status", params={"refresh": 1})
        assert probe.status_code == 200
        probe_body = probe.json()
        assert probe_body["backend"] == "ssh"
        assert probe_body["state"] == "ready"
        assert probe_body["label"] == "Appareil prêt (SSH + ipainstaller)"
        assert stubs and stubs[-1].config.host == "192.168.1.50"
        assert stubs[-1].config.port == 2222
        assert stubs[-1].config.password == "s3cret"

        # Testing another config does not persist it.
        tested = client.post(
            "/api/device/test",
            json={"backend": "mock", "host": "10.0.0.9", "port": 22, "username": "root"},
        )
        assert tested.status_code == 200
        assert tested.json()["state"] == "ready"
        assert client.get("/api/device/config").json()["backend"] == "ssh"

        tested_ssh = client.post(
            "/api/device/test",
            json={"backend": "ssh", "host": "192.168.1.77", "port": 22, "username": "root", "password": "other"},
        )
        assert tested_ssh.status_code == 200
        assert tested_ssh.json()["backend"] == "ssh"
        assert stubs[-1].config.host == "192.168.1.77"
        assert stubs[-1].config.password == "other"
        assert client.get("/api/device/config").json()["host"] == "192.168.1.50"

        # Saving without a password keeps the stored one.
        resaved = client.put(
            "/api/device/config",
            json={"backend": "mock", "host": "192.168.1.50", "port": 2222, "username": "root"},
        )
        assert resaved.status_code == 200
        assert resaved.json()["backend"] == "mock"
        assert dm.config.password == "s3cret"


def test_device_test_endpoint_reports_ssh_failure_as_status(make_settings):
    settings = make_settings()

    def failing_factory(config):
        return StubSSHBackend(config, error=DeviceOfflineError("Appareil injoignable sur 192.168.1.99:22."))

    dm = DeviceManager(settings, ssh_backend_factory=failing_factory)
    with running_app(make_settings, device_manager=dm) as (client, *_):
        response = client.post(
            "/api/device/test",
            json={"backend": "ssh", "host": "192.168.1.99", "port": 22, "username": "root"},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["connected"] is False
        assert body["state"] == "offline"
        assert body["error_code"] == "device_offline"
        assert body["label"] == "Appareil hors ligne"
        assert "injoignable" in body["message"]


def test_cache_clear_endpoint(make_settings):
    with running_app(make_settings) as (client, settings, registry, dm, cache):
        cache.set_json("custom:key", {"v": 1}, ttl=60)
        assert cache.get_json("custom:key") == {"v": 1}
        response = client.post("/api/cache/clear")
        assert response.status_code == 200
        assert "vidé" in response.json()["message"]
        assert cache.get_json("custom:key") is None
        assert client.get("/api/health").status_code == 200


def test_validation_and_not_found_edges(make_settings):
    with running_app(make_settings) as (client, *_):
        assert client.get("/api/search", params={"page": 0}).status_code == 422
        assert client.get("/api/search", params={"per_page": 51}).status_code == 422
        assert client.put("/api/device/config", json={"backend": "ssh", "host": "x", "port": 70000}).status_code == 422
        assert client.get("/api/apps/demo").status_code == 404
        assert client.get("/api/jobs").status_code == 200
