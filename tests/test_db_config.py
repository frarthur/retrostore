"""SQLite cache, utilities, settings and job recovery tests."""

from __future__ import annotations

import time

from retrostore.config import Settings
from retrostore.db import SQLiteCache
from retrostore.jobs import JobManager
from retrostore.models import Job
from retrostore.util import (
    ascii_slug,
    cache_key_for,
    describe_compat,
    is_compatible_ios9,
    normalize_architectures,
    normalize_search_text,
    parse_version,
    safe_remote_filename,
    sniff_image_type,
    version_lte,
)
from tests.helpers import StaticProvider, provider_info


def test_cache_ttl_expiry_and_delete(tmp_path):
    now = [1000.0]
    cache = SQLiteCache(tmp_path / "cache.db", clock=lambda: now[0])
    cache.set_json("k", {"a": 1}, ttl=10)
    assert cache.get_json("k") == {"a": 1}
    now[0] = 1009.9
    assert cache.get_json("k") == {"a": 1}
    now[0] = 1010.1
    assert cache.get_json("k") is None
    # Expired entry was removed.
    with cache._connect() as conn:  # noqa: SLF001 - test-only inspection
        assert conn.execute("SELECT COUNT(*) FROM kv_cache WHERE key='k'").fetchone()[0] == 0

    cache.set_json("forever", [1, 2, 3], ttl=None)
    now[0] = 999999.0
    assert cache.get_json("forever") == [1, 2, 3]

    cache.set_json("alpha:1", {"x": 1})
    cache.set_json("alpha:2", {"x": 2})
    cache.set_json("beta:1", {"x": 3})
    assert cache.count_prefix("alpha:") == 2
    cache.delete("alpha:1")
    assert cache.count_prefix("alpha:") == 1
    cache.clear_cache()
    assert cache.count_prefix("") == 0
    assert cache.get_json("forever") is None


def test_cache_survives_reopen(tmp_path):
    path = tmp_path / "persist.db"
    cache = SQLiteCache(path)
    cache.set_json("key", {"hello": "monde"}, ttl=60)
    cache.save_job("job1", {"job_id": "job1", "n": 1}, updated_at=1.0)
    cache2 = SQLiteCache(path)
    assert cache2.get_json("key") == {"hello": "monde"}
    assert cache2.get_job("job1") == {"job_id": "job1", "n": 1}
    assert [j["job_id"] for j in cache2.list_jobs()] == ["job1"]
    cache2.save_job("job2", {"job_id": "job2"}, updated_at=2.0)
    cache2.prune_jobs(keep=1)
    assert [j["job_id"] for j in cache2.list_jobs()] == ["job2"]


def test_version_helpers():
    assert parse_version("9.3.5") == (9, 3, 5)
    assert parse_version("9.3") == (9, 3, 0)
    assert parse_version("9.3.5b1") == (9, 3, 5)
    assert parse_version("") is None
    assert parse_version("nope") is None
    assert version_lte("9.3.5", "9.3.5") is True
    assert version_lte("9.3.4", "9.3.5") is True
    assert version_lte("9.3.6", "9.3.5") is False
    assert version_lte("10.0", "9.3.5") is False
    assert version_lte(None, "9.3.5") is False


def test_compatibility_and_arch_normalisation():
    assert normalize_architectures(["ARM64", "armv7", "armv7", "arm"]) == ["armv7", "arm64"]
    assert normalize_architectures(["armv7s", "armv6", "x86_64"]) == ["armv6", "armv7s", "x86_64"]
    assert normalize_architectures(None) == []
    assert is_compatible_ios9(["armv7"], "9.3.5") is True
    assert is_compatible_ios9(["armv7", "arm64"], "4.3") is True
    assert is_compatible_ios9(["armv7"], "9.3.6") is False
    assert is_compatible_ios9(["arm64"], "9.0") is False
    assert is_compatible_ios9(["armv6"], "4.0") is False
    assert is_compatible_ios9(["armv7"], None) is False
    assert "Compatible iOS 9.3.5 32 bits" in describe_compat(["armv7"], "8.0")
    bad = describe_compat(["arm64"], "12.0")
    assert "Incompatible" in bad and "armv7" in bad and "12.0" in bad


def test_text_and_filename_helpers():
    assert normalize_search_text("  Météo   Rétro  ") == "meteo retro"
    assert ascii_slug("Été à Paris !!!") == "ete-a-paris"
    assert ascii_slug("") == "app"
    name = safe_remote_filename("Plants vs. Zombies™ / HD", "1.9.13 beta", "legacystore", "12345")
    assert name.startswith("retrostore-plants-vs-zombies")
    assert name.endswith(".ipa")
    assert name == name.lower()
    assert all(ch.isalnum() or ch in ".-_" for ch in name)
    assert "/" not in name and " " not in name
    assert name == safe_remote_filename("Plants vs. Zombies™ / HD", "1.9.13 beta", "legacystore", "12345")
    assert name != safe_remote_filename("Plants vs. Zombies™ / HD", "1.9.13 beta", "legacystore", "54321")
    assert len(safe_remote_filename("x" * 500, "9" * 50, "p", "1")) <= 96
    assert sniff_image_type(b"\x89PNG\r\n\x1a\n" + b"0" * 10) == "image/png"
    assert sniff_image_type(b"\xff\xd8\xff\xe0" + b"0" * 10) == "image/jpeg"
    assert sniff_image_type(b"GIF89a" + b"0" * 10) == "image/gif"
    assert sniff_image_type(b"not an image") is None
    assert sniff_image_type(None) is None
    assert cache_key_for("a", "b") == cache_key_for("a", "b")
    assert cache_key_for("a", "b") != cache_key_for("a", "c")


def test_settings_from_env(monkeypatch, tmp_path):
    monkeypatch.setenv("RETROSTORE_DATA_DIR", str(tmp_path / "envdata"))
    monkeypatch.setenv("RETROSTORE_PROVIDERS", "demo, legacystore")
    monkeypatch.setenv("RETROSTORE_DEVICE_BACKEND", "ssh")
    monkeypatch.setenv("RETROSTORE_DEVICE_HOST", "192.168.1.50")
    monkeypatch.setenv("RETROSTORE_DEVICE_PORT", "2222")
    monkeypatch.setenv("RETROSTORE_DEVICE_USER", "mobile")
    monkeypatch.setenv("RETROSTORE_DEVICE_PASSWORD", "s3cret")
    monkeypatch.setenv("RETROSTORE_MOCK_MODE", "transfer")
    monkeypatch.setenv("RETROSTORE_MOCK_DELAY_MS", "10")
    monkeypatch.setenv("RETROSTORE_MAX_DOWNLOAD_MB", "8")
    monkeypatch.setenv("RETROSTORE_JOB_WORKERS", "0")
    settings = Settings.from_env()
    assert settings.data_dir == (tmp_path / "envdata").resolve()
    assert settings.providers == ("demo", "legacystore")
    assert settings.device_backend == "ssh"
    assert settings.device_host == "192.168.1.50"
    assert settings.device_port == 2222
    assert settings.device_username == "mobile"
    assert settings.device_password == "s3cret"
    assert settings.mock_mode == "transfer"
    assert settings.mock_delay_ms == 10
    assert settings.max_download_bytes == 8 * 1024 * 1024
    assert settings.job_workers == 1  # clamped to minimum 1
    assert settings.db_path == settings.data_dir / "retrostore.db"


def test_settings_invalid_values_are_sanitised(make_settings):
    s = make_settings(device_backend="weird", mock_mode="explode", job_workers=-3, target_ios="9.3.5")
    assert s.device_backend == "mock"
    assert s.mock_mode == "success"
    assert s.job_workers == 1
    s.ensure_dirs()
    assert s.ipa_cache_dir.is_dir() and s.icon_cache_dir.is_dir() and s.screenshot_cache_dir.is_dir()


def test_job_manager_recovers_interrupted_jobs(make_settings):
    settings = make_settings(providers=("demo",))
    cache = SQLiteCache(settings.db_path)
    now = "2026-01-01T00:00:00Z"
    active = Job(
        job_id="stale000001",
        provider="demo",
        app_id="pixel-quest",
        app_title="Pixel Quest",
        status="downloading",
        progress=30,
        message="Téléchargement…",
        created_at=now,
        updated_at=now,
        started_at=now,
    )
    done = Job(
        job_id="done0000001",
        provider="demo",
        app_id="cassette-deck",
        app_title="Cassette Deck",
        status="completed",
        progress=100,
        message="OK",
        created_at=now,
        updated_at=now,
        finished_at=now,
    )
    cache.save_job(active.job_id, active.model_dump(mode="json"), updated_at=1.0)
    cache.save_job(done.job_id, done.model_dump(mode="json"), updated_at=2.0)
    registry, _ = __import__("tests.helpers", fromlist=["new_registry"]).new_registry(
        settings,
        [StaticProvider(cache, settings, provider_info("demo", "Démo"))],
    )
    from retrostore.devices.manager import DeviceManager

    manager = JobManager(settings, cache, registry, DeviceManager(settings))
    try:
        recovered = manager.get_job("stale000001")
        assert recovered is not None
        assert recovered.status == "failed"
        assert recovered.error_code == "server_restarted"
        assert "redémarré" in (recovered.error or "")
        assert recovered.finished_at
        assert manager.get_job("done0000001").status == "completed"
        assert manager.active_count() == 0
    finally:
        manager.shutdown()
