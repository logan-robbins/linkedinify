"""SQLite persistence for seen posts and notification log."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path.home() / ".linkedinify" / "linkedinify.db"


class Database:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or DEFAULT_DB_PATH
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path))
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS seen_posts (
                post_id TEXT PRIMARY KEY,
                author TEXT,
                content TEXT,
                discovered_at TEXT
            );

            CREATE TABLE IF NOT EXISTS action_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                action TEXT,
                details TEXT,
                timestamp TEXT
            );
        """)
        self.conn.commit()

    # -- seen posts ----------------------------------------------------------

    def is_seen(self, post_id: str) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM seen_posts WHERE post_id = ?", (post_id,)
        ).fetchone()
        return row is not None

    def mark_seen(self, post_id: str, author: str, content: str) -> None:
        self.conn.execute(
            "INSERT OR IGNORE INTO seen_posts (post_id, author, content, discovered_at) VALUES (?, ?, ?, ?)",
            (post_id, author, content, datetime.now().isoformat()),
        )
        self.conn.commit()

    # -- action log ----------------------------------------------------------

    def log_action(self, action: str, details: str = "") -> None:
        self.conn.execute(
            "INSERT INTO action_log (action, details, timestamp) VALUES (?, ?, ?)",
            (action, details, datetime.now().isoformat()),
        )
        self.conn.commit()

    def get_recent_actions(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM action_log ORDER BY timestamp DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]

    def close(self) -> None:
        self.conn.close()
