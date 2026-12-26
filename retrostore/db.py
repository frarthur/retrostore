"""SQLite-backed metadata cache and job persistence."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Callable


class SQLiteCache:
    """Tiny thread-safe key/value cache + job store.

    One connection is opened per operation: simple, safe across the API thread
    pool and the background job worker, and cheap for this workload.
    """

    def __init__(self, path: Path, clock: Callable[[], float] = time.time) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._clock = clock
        self._write_lock = threading.Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 15000")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS kv_cache (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    expires_at REAL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    job_id TEXT PRIMARY KEY,
                    updated_at REAL NOT NULL,
                    data TEXT NOT NULL
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_jobs_updated ON jobs(updated_at DESC)")

    # -- key/value cache ----------------------------------------------------

    def get_json(self, key: str) -> Any | None:
        with self._connect() as conn:
            row = conn.execute("SELECT value, expires_at FROM kv_cache WHERE key = ?", (key,)).fetchone()
            if row is None:
                return None
            if row["expires_at"] is not None and row["expires_at"] <= self._clock():
                conn.execute("DELETE FROM kv_cache WHERE key = ?", (key,))
                return None
            try:
                return json.loads(row["value"])
            except (TypeError, ValueError):
                return None

    def set_json(self, key: str, value: Any, ttl: float | None = None) -> None:
        now = self._clock()
        expires_at = now + ttl if ttl is not None and ttl > 0 else None
        payload = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        with self._write_lock, self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO kv_cache(key, value, created_at, expires_at) VALUES (?, ?, ?, ?)",
                (key, payload, now, expires_at),
            )

    def delete(self, key: str) -> None:
        with self._write_lock, self._connect() as conn:
            conn.execute("DELETE FROM kv_cache WHERE key = ?", (key,))

    def count_prefix(self, prefix: str) -> int:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS n FROM kv_cache WHERE key LIKE ? ESCAPE '\\'",
                (prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%",),
            ).fetchone()
            return int(row["n"]) if row else 0

    def clear_cache(self) -> None:
        with self._write_lock, self._connect() as conn:
            conn.execute("DELETE FROM kv_cache")

    # -- jobs ---------------------------------------------------------------

    def save_job(self, job_id: str, data: dict[str, Any], updated_at: float | None = None) -> None:
        payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        with self._write_lock, self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO jobs(job_id, updated_at, data) VALUES (?, ?, ?)",
                (job_id, updated_at if updated_at is not None else self._clock(), payload),
            )

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT data FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
            if row is None:
                return None
            try:
                return json.loads(row["data"])
            except (TypeError, ValueError):
                return None

    def list_jobs(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT data FROM jobs ORDER BY updated_at DESC LIMIT ?", (int(limit),)).fetchall()
        jobs: list[dict[str, Any]] = []
        for row in rows:
            try:
                jobs.append(json.loads(row["data"]))
            except (TypeError, ValueError):
                continue
        return jobs

    def prune_jobs(self, keep: int = 100) -> None:
        with self._write_lock, self._connect() as conn:
            conn.execute(
                """
                DELETE FROM jobs WHERE job_id NOT IN (
                    SELECT job_id FROM jobs ORDER BY updated_at DESC LIMIT ?
                )
                """,
                (int(keep),),
            )
