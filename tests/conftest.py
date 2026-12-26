"""Pytest fixtures for RetroStore."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import pytest

from retrostore.config import Settings


@pytest.fixture
def make_settings(tmp_path: Path):
    """Build isolated Settings instances using temporary data directories."""

    def _make(**overrides: Any) -> Settings:
        defaults: dict[str, Any] = {
            "data_dir": tmp_path / "data",
            "providers": ("demo",),
            "mock_delay_ms": 0,
            "mock_mode": "success",
            "job_workers": 1,
            "target_ios": "9.3.5",
            "verify_crc": True,
        }
        defaults.update(overrides)
        settings = Settings(**defaults)
        settings.ensure_dirs()
        return settings

    return _make


@pytest.fixture
def settings(make_settings) -> Settings:
    return make_settings()


def wait_job(client, job_id: str, timeout: float = 6.0) -> dict:
    """Poll /api/jobs/{id} until a terminal state (for API tests)."""
    deadline = time.monotonic() + timeout
    last: dict | None = None
    while time.monotonic() < deadline:
        response = client.get(f"/api/jobs/{job_id}")
        assert response.status_code == 200
        last = response.json()
        if last["status"] in ("completed", "transferred", "failed", "cancelled"):
            return last
        time.sleep(0.02)
    raise AssertionError(f"job {job_id} did not finish in {timeout}s: {last}")
