"""SQLite persistence for media assets and durable processing jobs."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any


SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS assets (
    id TEXT PRIMARY KEY,
    url TEXT NOT NULL UNIQUE,
    provider TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    artist TEXT NOT NULL DEFAULT '',
    source_path TEXT NOT NULL,
    content_type TEXT NOT NULL,
    size INTEGER NOT NULL,
    instrumental_path TEXT,
    vocal_path TEXT,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    asset_id TEXT NOT NULL REFERENCES assets(id),
    kind TEXT NOT NULL,
    status TEXT NOT NULL,
    progress INTEGER NOT NULL DEFAULT 0,
    message TEXT NOT NULL DEFAULT '',
    error TEXT,
    result_json TEXT NOT NULL DEFAULT '{}',
    provider_upload_id TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS jobs_asset_idx ON jobs(asset_id, kind, created_at DESC);
"""


class Store:
    def __init__(self, data_dir: str | Path):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.data_dir / "karaoke.sqlite3"
        self._write_lock = threading.RLock()
        with self.connect() as db:
            db.executescript(SCHEMA)

    def connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.db_path, timeout=30)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    @staticmethod
    def _asset(row: sqlite3.Row | None) -> dict[str, Any] | None:
        return dict(row) if row is not None else None

    @staticmethod
    def _job(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        job = dict(row)
        try:
            job["result"] = json.loads(job.pop("result_json"))
        except (TypeError, json.JSONDecodeError):
            job["result"] = {}
            job.pop("result_json", None)
        return job

    def create_asset(self, asset: dict[str, Any]) -> None:
        with self._write_lock, self.connect() as db:
            db.execute(
                """INSERT INTO assets
                (id, url, provider, title, artist, source_path, content_type, size, created_at)
                VALUES (:id, :url, :provider, :title, :artist, :source_path,
                        :content_type, :size, :created_at)""",
                asset,
            )

    def get_asset(self, asset_id: str) -> dict[str, Any] | None:
        with self.connect() as db:
            return self._asset(db.execute("SELECT * FROM assets WHERE id=?", (asset_id,)).fetchone())

    def get_asset_by_url(self, url: str) -> dict[str, Any] | None:
        with self.connect() as db:
            return self._asset(db.execute("SELECT * FROM assets WHERE url=?", (url,)).fetchone())

    def delete_asset(self, asset_id: str) -> None:
        with self._write_lock, self.connect() as db:
            db.execute("DELETE FROM assets WHERE id=?", (asset_id,))

    def set_stem(self, asset_id: str, stem: str, path: str) -> None:
        if stem not in ("instrumental", "vocal"):
            raise ValueError("invalid stem")
        with self._write_lock, self.connect() as db:
            db.execute(f"UPDATE assets SET {stem}_path=? WHERE id=?", (path, asset_id))

    def create_job(self, job_id: str, asset_id: str, kind: str = "stems") -> dict[str, Any]:
        now = time.time()
        with self._write_lock, self.connect() as db:
            db.execute(
                """INSERT INTO jobs
                (id, asset_id, kind, status, progress, message, created_at, updated_at)
                VALUES (?, ?, ?, 'queued', 0, 'queued', ?, ?)""",
                (job_id, asset_id, kind, now, now),
            )
        return self.get_job(job_id)  # type: ignore[return-value]

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self.connect() as db:
            return self._job(db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone())

    def find_reusable_job(self, asset_id: str, kind: str = "stems") -> dict[str, Any] | None:
        with self.connect() as db:
            row = db.execute(
                """SELECT * FROM jobs WHERE asset_id=? AND kind=?
                   AND status IN ('queued', 'uploading', 'processing', 'ready')
                   ORDER BY created_at DESC LIMIT 1""",
                (asset_id, kind),
            ).fetchone()
            return self._job(row)

    def unfinished_jobs(self) -> list[dict[str, Any]]:
        with self.connect() as db:
            rows = db.execute(
                """SELECT * FROM jobs WHERE status IN ('queued', 'uploading', 'processing')
                   ORDER BY created_at"""
            ).fetchall()
            return [self._job(row) for row in rows]  # type: ignore[misc]

    def job_count(self) -> int:
        with self.connect() as db:
            return int(db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0])

    def update_job(
        self,
        job_id: str,
        *,
        status: str | None = None,
        progress: int | None = None,
        message: str | None = None,
        error: str | None = None,
        result: dict[str, Any] | None = None,
        provider_upload_id: str | None = None,
    ) -> None:
        fields = ["updated_at=?"]
        values: list[Any] = [time.time()]
        for key, value in (
            ("status", status),
            ("progress", progress),
            ("message", message),
            ("error", error),
            ("provider_upload_id", provider_upload_id),
        ):
            if value is not None:
                fields.append(f"{key}=?")
                values.append(value)
        if result is not None:
            fields.append("result_json=?")
            values.append(json.dumps(result, ensure_ascii=False))
        values.append(job_id)
        with self._write_lock, self.connect() as db:
            db.execute(f"UPDATE jobs SET {', '.join(fields)} WHERE id=?", values)

    def merge_job_result(self, job_id: str, values: dict[str, Any]) -> dict[str, Any]:
        with self._write_lock:
            job = self.get_job(job_id)
            if job is None:
                raise KeyError(job_id)
            result = job["result"]
            result.update(values)
            self.update_job(job_id, result=result)
            return result
