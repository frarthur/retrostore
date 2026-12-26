"""Download manager + install queue tests (offline, synthetic packages only)."""

from __future__ import annotations

import threading
import time
from pathlib import Path

import httpx
import pytest

from retrostore.db import SQLiteCache
from retrostore.devices.base import DeviceOfflineError
from retrostore.devices.manager import DeviceManager
from retrostore.devices.mock import MockDeviceBackend
from retrostore.errors import IncompatibleIpaError
from retrostore.jobs import JobManager
from retrostore.providers.demo import DemoProvider
from retrostore.providers.registry import ProviderRegistry
from retrostore.synthetic import make_synthetic_ipa
from retrostore.util import media_cache_name
from tests.helpers import (
    LocalPackageProvider,
    StaticProvider,
    make_png,
    make_record,
    provider_info,
    wait_for,
)


def make_device_manager(settings, mode: str = "success", delay_ms: int = 0) -> DeviceManager:
    return DeviceManager(
        settings,
        mock_backend_factory=lambda config: MockDeviceBackend(mode=mode, delay_ms=delay_ms, target_ios=settings.target_ios),
    )


def make_manager(settings, extra_providers=None, *, mode="success", delay_ms=0, transport=None, device_manager=None):
    cache = SQLiteCache(settings.db_path)
    providers = [DemoProvider(cache, settings)] + list(extra_providers or [])
    registry = ProviderRegistry(providers, cache)
    dm = device_manager or make_device_manager(settings, mode=mode, delay_ms=delay_ms)
    manager = JobManager(settings, cache, registry, dm, http_transport=transport)
    return manager, registry, cache


def wait_job(manager: JobManager, job_id: str, timeout: float = 6.0):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        last = manager.get_job(job_id)
        if last is not None and last.status in ("completed", "transferred", "failed", "cancelled"):
            return last
        time.sleep(0.01)
    raise AssertionError(f"job {job_id} did not finish: {last}")


class BytesStream(httpx.SyncByteStream):
    def __init__(self, chunks: list[bytes], delay: float = 0.0) -> None:
        self.chunks = chunks
        self.delay = delay

    def __iter__(self):
        for chunk in self.chunks:
            if self.delay:
                time.sleep(self.delay)
            yield chunk

    def close(self) -> None:
        pass


def test_demo_job_success_caches_package_and_icon(settings):
    manager, registry, cache = make_manager(settings)
    try:
        demo = DemoProvider(cache, settings)
        record = __import__("asyncio").run(demo.get_app("pixel-quest"))
        job, deduplicated = manager.submit(record)
        assert deduplicated is False
        assert job.status == "queued"
        assert job.provider == "demo"
        final = wait_job(manager, job.job_id)
        assert final.status == "completed"
        assert final.progress == 100
        assert final.cache_hit is False
        assert final.error is None and final.error_code is None
        assert final.can_cancel is False and final.active is False
        assert final.inspection is not None
        assert final.inspection.architectures == ["armv7"]
        assert final.inspection.bundle_id == "fr.retrostore.demo.pixelquest"
        assert final.inspection.version == "1.4.2"
        assert final.inspection.icon_found is True
        assert final.result is not None
        assert final.result.status == "installed"
        assert "installé" in final.result.message.lower()
        assert final.result.device_backend == "mock"
        assert final.filename and final.filename.startswith("retrostore-pixel-quest-1-4-2-")
        assert final.filename.endswith(".ipa")
        assert final.bytes_downloaded == final.file_size == final.bytes_transferred == final.total_bytes
        assert final.started_at and final.finished_at
        assert final.progress == 100

        cached_ipa = list(settings.ipa_cache_dir.glob("*.ipa"))
        assert len(cached_ipa) == 1
        assert cached_ipa[0].stat().st_size == final.file_size
        icon_cache = settings.icon_cache_dir / f"{media_cache_name('demo', 'pixel-quest')}.img"
        assert icon_cache.is_file()
        assert icon_cache.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
        assert manager.active_count() == 0
        assert [j.job_id for j in manager.list_jobs()] == [job.job_id]
    finally:
        manager.shutdown()


def test_second_install_uses_cached_package(settings):
    manager, registry, cache = make_manager(settings)
    try:
        demo = DemoProvider(cache, settings)
        record = __import__("asyncio").run(demo.get_app("cassette-deck"))
        first, _ = manager.submit(record)
        first_final = wait_job(manager, first.job_id)
        assert first_final.status == "completed" and first_final.cache_hit is False
        second, dedup = manager.submit(record)
        second_final = wait_job(manager, second.job_id)
        assert dedup is False
        assert second_final.status == "completed"
        assert second_final.cache_hit is True
        assert second_final.file_size == first_final.file_size
        assert len(list(settings.ipa_cache_dir.glob("*.ipa"))) == 1
    finally:
        manager.shutdown()


def test_active_job_is_deduplicated(settings):
    manager, registry, cache = make_manager(settings, delay_ms=150)
    try:
        demo = DemoProvider(cache, settings)
        record = __import__("asyncio").run(demo.get_app("pixel-quest"))
        first, dedup1 = manager.submit(record)
        second, dedup2 = manager.submit(record)
        assert dedup1 is False
        assert dedup2 is True
        assert second.job_id == first.job_id
        final = wait_job(manager, first.job_id)
        assert final.status == "completed"
        assert len(manager.list_jobs()) == 1
    finally:
        manager.shutdown()


def test_incompatible_record_is_rejected_before_queueing(settings):
    manager, registry, cache = make_manager(settings)
    try:
        demo = DemoProvider(cache, settings)
        record = __import__("asyncio").run(demo.get_app("neon-rush-hd"))
        with pytest.raises(IncompatibleIpaError) as excinfo:
            manager.submit(record)
        assert "armv7" in str(excinfo.value)
        assert manager.list_jobs() == []
    finally:
        manager.shutdown()


def test_mock_transfer_mode_produces_transferred_status(settings):
    manager, registry, cache = make_manager(settings, mode="transfer")
    try:
        demo = DemoProvider(cache, settings)
        record = __import__("asyncio").run(demo.get_app("meteo-retro"))
        job, _ = manager.submit(record)
        final = wait_job(manager, job.job_id)
        assert final.status == "transferred"
        assert final.progress == 100
        assert final.result is not None
        assert final.result.status == "transferred"
        assert "Transféré" in final.message
        assert "Filza" in final.result.message
        assert final.result.remote_path == f"/var/mobile/Documents/{final.filename}"
        assert final.error is None
    finally:
        manager.shutdown()


def test_mock_device_offline_and_auth_failures(settings):
    for mode, code in (("offline", "device_offline"), ("auth", "device_auth_failed")):
        manager, registry, cache = make_manager(settings, mode=mode)
        try:
            demo = DemoProvider(cache, settings)
            record = __import__("asyncio").run(demo.get_app("pixel-quest"))
            job, _ = manager.submit(record)
            final = wait_job(manager, job.job_id)
            assert final.status == "failed"
            assert final.error_code == code
            assert final.error
            assert final.message in ("Appareil hors ligne", "Authentification refusée")
            assert final.inspection is not None  # package was inspected before device step
            assert final.result is None
        finally:
            manager.shutdown()
        if code == "device_offline":
            assert "hors ligne" in final.error  # type: ignore[union-attr]


def test_downloaded_but_incompatible_package_is_refused(settings, tmp_path):
    package = make_synthetic_ipa(
        bundle_id="test.arm64.only",
        name="Arm64 Only",
        version="2.0",
        min_ios="9.0",
        architectures=["arm64"],
    )
    cache = SQLiteCache(settings.db_path)
    info = provider_info("fixture", "Fixture")
    record = make_record(
        "arm64-app",
        "fixture",
        "Arm64 Only",
        compatible=None,
        min_ios="9.0",
        architectures=["arm64"],
        version="2.0",
        download_url="demo://fixture-arm64",
    )
    provider = LocalPackageProvider(cache, settings, info, record, package)
    manager = JobManager(
        settings,
        cache,
        ProviderRegistry([provider], cache),
        make_device_manager(settings),
    )
    try:
        job, _ = manager.submit(record)
        final = wait_job(manager, job.job_id)
        assert final.status == "failed"
        assert final.error_code == "incompatible_ipa"
        assert final.inspection is not None
        assert final.inspection.architectures == ["arm64"]
        assert "armv7" in (final.error or "")
        assert "iOS 9.3.5" in (final.error or "")
        assert final.result is None
        assert final.can_cancel is False
        # Icon was still extracted and cached for the UI.
        icon_cache = settings.icon_cache_dir / f"{media_cache_name('fixture', 'arm64-app')}.img"
        assert icon_cache.is_file()
        assert len(manager.list_jobs()) == 1
    finally:
        manager.shutdown()


def test_invalid_ipa_download_fails_and_removes_partial(settings):
    cache = SQLiteCache(settings.db_path)
    info = provider_info("fixture", "Fixture")
    record = make_record("badzip", "fixture", "Bad Zip", compatible=None, download_url="demo://fixture-bad")
    provider = LocalPackageProvider(cache, settings, info, record, b"definitely not a zip archive")
    manager = JobManager(settings, cache, ProviderRegistry([provider], cache), make_device_manager(settings))
    try:
        job, _ = manager.submit(record)
        final = wait_job(manager, job.job_id)
        assert final.status == "failed"
        assert final.error_code == "invalid_ipa"
        assert "IPA valide" in (final.error or "")
        assert list(settings.ipa_cache_dir.glob("*")) == []
    finally:
        manager.shutdown()


def test_corrupt_cache_entry_is_redownloaded(settings):
    cache = SQLiteCache(settings.db_path)
    demo = DemoProvider(cache, settings)
    record = __import__("asyncio").run(demo.get_app("bloc-notes-9"))
    # Precompute cache path and poison it.
    manager = JobManager(settings, cache, ProviderRegistry([demo], cache), make_device_manager(settings))
    target = manager._cache_target(record)  # noqa: SLF001
    target.write_bytes(b"corrupted cache data")
    try:
        job, _ = manager.submit(record)
        final = wait_job(manager, job.job_id)
        assert final.status == "completed"
        assert final.cache_hit is False
        assert final.file_size > 1000
        assert target.read_bytes()[:2] == b"PK"
    finally:
        manager.shutdown()


def test_http_download_success_dedupes_cache_and_uses_length(settings):
    package = make_synthetic_ipa(name="HttpApp", bundle_id="test.http.app", version="1.2", min_ios="7.0")
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if request.url.path == "/ok.ipa":
            return httpx.Response(200, content=package, headers={"content-type": "application/octet-stream"})
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    cache = SQLiteCache(settings.db_path)
    info = provider_info("httpprov", "HTTP Provider")
    record = make_record(
        "http-app",
        "httpprov",
        "Http App",
        version="1.2",
        size=len(package),
        download_url="https://example.test/ok.ipa",
    )
    provider = StaticProvider(cache, settings, info, [record])
    manager = JobManager(settings, cache, ProviderRegistry([provider], cache), make_device_manager(settings), http_transport=transport)
    try:
        job, _ = manager.submit(record)
        final = wait_job(manager, job.job_id)
        assert final.status == "completed"
        assert final.cache_hit is False
        assert final.bytes_downloaded == final.total_bytes == len(package)
        assert len(calls) == 1
        assert str(calls[0].url) == "https://example.test/ok.ipa"
        assert calls[0].headers.get("user-agent", "").startswith("RetroStore/")
        assert final.inspection is not None and final.inspection.bundle_id == "test.http.app"

        second, _ = manager.submit(record)
        second_final = wait_job(manager, second.job_id)
        assert second_final.status == "completed"
        assert second_final.cache_hit is True
        assert len(calls) == 1  # no second HTTP request
    finally:
        manager.shutdown()


def test_http_404_and_unexpected_zip_errors(settings, tmp_path, make_settings):
    def not_found(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, text="gone")

    transport = httpx.MockTransport(not_found)
    cache = SQLiteCache(settings.db_path)
    info = provider_info("httpprov", "HTTP Provider")
    record = make_record("gone", "httpprov", "Gone", size=1000, download_url="https://example.test/gone.ipa")
    provider = StaticProvider(cache, settings, info, [record])
    manager = JobManager(settings, cache, ProviderRegistry([provider], cache), make_device_manager(settings), http_transport=transport)
    try:
        job, _ = manager.submit(record)
        final = wait_job(manager, job.job_id)
        assert final.status == "failed"
        assert final.error_code == "http_error"
        assert "HTTP 404" in (final.error or "")
        assert list(settings.ipa_cache_dir.glob("*")) == []
    finally:
        manager.shutdown()

    # Record says 1000 bytes, stream sends 4: size mismatch must abort.
    def short_stream(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, stream=BytesStream([b"tiny"]))

    cache2 = SQLiteCache(tmp_path / "second.db")
    settings2 = make_settings(data_dir=tmp_path / "data2")
    record2 = make_record("short", "httpprov", "Short", size=1000, download_url="https://example.test/short.ipa")
    provider2 = StaticProvider(cache2, settings2, info, [record2])
    manager2 = JobManager(
        settings2,
        cache2,
        ProviderRegistry([provider2], cache2),
        make_device_manager(settings2),
        http_transport=httpx.MockTransport(short_stream),
    )
    try:
        job, _ = manager2.submit(record2)
        final = wait_job(manager2, job.job_id)
        assert final.status == "failed"
        assert final.error_code == "size_mismatch"
        assert "1000" in (final.error or "")
        assert list(settings2.ipa_cache_dir.glob("*")) == []
    finally:
        manager2.shutdown()


def test_http_too_large_is_rejected(settings):
    def handler(request: httpx.Request) -> httpx.Response:
        # No Content-Length header: RetroStore falls back to the provider's size.
        return httpx.Response(200, stream=BytesStream([b"x" * 10]))

    small_settings = __import__("dataclasses").replace(settings, max_download_bytes=1024 * 1024)
    cache = SQLiteCache(small_settings.db_path)
    info = provider_info("httpprov", "HTTP Provider")
    record = make_record("huge", "httpprov", "Huge", size=2 * 1024 * 1024, download_url="https://example.test/huge.ipa")
    provider = StaticProvider(cache, small_settings, info, [record])
    manager = JobManager(
        small_settings,
        cache,
        ProviderRegistry([provider], cache),
        make_device_manager(small_settings),
        http_transport=httpx.MockTransport(handler),
    )
    try:
        job, _ = manager.submit(record)
        final = wait_job(manager, job.job_id)
        assert final.status == "failed"
        assert final.error_code == "too_large"
        assert list(small_settings.ipa_cache_dir.glob("*")) == []
    finally:
        manager.shutdown()


def test_cancel_during_slow_download_cleans_up(settings):
    chunk = b"x" * 4096
    total_chunks = 90

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, stream=BytesStream([chunk] * total_chunks, delay=0.01))

    cache = SQLiteCache(settings.db_path)
    info = provider_info("httpprov", "HTTP Provider")
    record = make_record(
        "slow",
        "httpprov",
        "Slow App",
        size=len(chunk) * total_chunks,
        download_url="https://example.test/slow.ipa",
    )
    provider = StaticProvider(cache, settings, info, [record])
    manager = JobManager(
        settings,
        cache,
        ProviderRegistry([provider], cache),
        make_device_manager(settings),
        http_transport=httpx.MockTransport(handler),
    )
    try:
        job, _ = manager.submit(record)
        wait_for(lambda: (manager.get_job(job.job_id).bytes_downloaded or 0) > 0, timeout=3.0)
        requested_job, requested = manager.cancel(job.job_id)
        assert requested is True
        assert requested_job is not None and requested_job.cancel_requested is True
        final = wait_job(manager, job.job_id)
        assert final.status == "cancelled"
        assert final.message == "Installation annulée."
        assert final.cancel_requested is True
        assert final.error is None
        assert final.result is None
        assert list(settings.ipa_cache_dir.glob("*")) == []
        # Cancelling again is a no-op.
        again, requested_again = manager.cancel(job.job_id)
        assert requested_again is False and again.status == "cancelled"
    finally:
        manager.shutdown()


def test_queued_jobs_are_cancelled_immediately(settings):
    manager, registry, cache = make_manager(settings, delay_ms=300)
    try:
        demo = DemoProvider(cache, settings)
        rec1 = __import__("asyncio").run(demo.get_app("pixel-quest"))
        rec2 = __import__("asyncio").run(demo.get_app("cassette-deck"))
        job1, _ = manager.submit(rec1)
        job2, _ = manager.submit(rec2)
        wait_for(lambda: manager.get_job(job1.job_id).status == "transferring", timeout=3.0)
        assert manager.get_job(job2.job_id).status == "queued"
        cancelled, requested = manager.cancel(job2.job_id)
        assert requested is True
        assert cancelled.status == "cancelled"
        assert "avant démarrage" in cancelled.message
        # Cancel the running job too.
        _, requested1 = manager.cancel(job1.job_id)
        assert requested1 is True
        final1 = wait_job(manager, job1.job_id)
        assert final1.status == "cancelled"
        assert manager.active_count() == 0
        assert manager.get_job(job2.job_id).status == "cancelled"
    finally:
        manager.shutdown()


def test_jobs_persist_across_manager_restart(settings):
    manager, registry, cache = make_manager(settings)
    demo = DemoProvider(cache, settings)
    record = __import__("asyncio").run(demo.get_app("horloge-flip"))
    job, _ = manager.submit(record)
    final = wait_job(manager, job.job_id)
    assert final.status == "completed"
    manager.shutdown()

    manager2 = JobManager(settings, cache, registry, make_device_manager(settings))
    try:
        loaded = manager2.get_job(job.job_id)
        assert loaded is not None
        assert loaded.status == "completed"
        assert loaded.result is not None and loaded.result.status == "installed"
        assert [j.job_id for j in manager2.list_jobs()] == [job.job_id]
        assert manager2.active_count() == 0
    finally:
        manager2.shutdown()


def test_unknown_job_operations_are_safe(settings):
    manager, _, _ = make_manager(settings)
    try:
        assert manager.get_job("missing") is None
        job, requested = manager.cancel("missing")
        assert job is None and requested is False
    finally:
        manager.shutdown()
