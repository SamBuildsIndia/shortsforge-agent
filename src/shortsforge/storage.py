"""SQLite-backed project history for the web dashboard.

Local-first and single-user by design: the dashboard runs on your own
machine, so there is no authentication. Do not expose it to the public
internet without adding auth first (see README limitations).
"""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    title         TEXT NOT NULL,
    language      TEXT NOT NULL,
    scene_count   INTEGER NOT NULL,
    total_seconds REAL NOT NULL,
    provider      TEXT NOT NULL,
    created_at    TEXT NOT NULL,
    project_json  TEXT NOT NULL,
    plan_json     TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_projects_created_at ON projects (created_at DESC);
"""

DEFAULT_DB_PATH = Path.home() / ".shortsforge" / "history.db"


class HistoryStore:
    """Thread-safe wrapper around one SQLite database file."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        with self._connect() as conn:
            conn.executescript(_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def save(self, plan_result: dict[str, Any]) -> int:
        """Persist a plan_payload() result; returns the new history id."""
        summary = plan_result["summary"]
        created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._lock, self._connect() as conn:
            cursor = conn.execute(
                "INSERT INTO projects (title, language, scene_count, total_seconds,"
                " provider, created_at, project_json, plan_json)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    summary["title"],
                    summary["language"],
                    summary["scene_count"],
                    summary["total_seconds"],
                    plan_result.get("quota", {}).get("provider", ""),
                    created_at,
                    json.dumps(plan_result["project"], ensure_ascii=False),
                    json.dumps(plan_result, ensure_ascii=False),
                ),
            )
            conn.commit()
            return int(cursor.lastrowid)

    def list(self, limit: int = 50) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 200))
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT id, title, language, scene_count, total_seconds, provider,"
                " created_at FROM projects ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def get(self, project_id: int) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM projects WHERE id = ?", (project_id,)
            ).fetchone()
        if row is None:
            return None
        record = dict(row)
        record["project"] = json.loads(record.pop("project_json"))
        record["plan"] = json.loads(record.pop("plan_json"))
        return record

    def delete(self, project_id: int) -> bool:
        with self._lock, self._connect() as conn:
            cursor = conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
            conn.commit()
            return cursor.rowcount > 0

    def count(self) -> int:
        with self._lock, self._connect() as conn:
            return int(conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0])
