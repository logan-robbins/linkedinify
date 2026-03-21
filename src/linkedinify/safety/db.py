"""SQLite persistence for seen posts, drafts, and action log."""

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

            CREATE TABLE IF NOT EXISTS drafts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                post_id TEXT,
                post_author TEXT,
                post_content TEXT,
                draft_text TEXT,
                status TEXT DEFAULT 'pending',
                created_at TEXT,
                updated_at TEXT,
                UNIQUE(post_id)
            );

            CREATE TABLE IF NOT EXISTS posted_comments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                post_id TEXT,
                comment_text TEXT,
                posted_at TEXT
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

    # -- drafts --------------------------------------------------------------

    def save_draft(
        self, post_id: str, post_author: str, post_content: str, draft_text: str
    ) -> int:
        now = datetime.now().isoformat()
        cursor = self.conn.execute(
            """INSERT OR REPLACE INTO drafts
               (post_id, post_author, post_content, draft_text, status, created_at, updated_at)
               VALUES (?, ?, ?, ?, 'pending', ?, ?)""",
            (post_id, post_author, post_content, draft_text, now, now),
        )
        self.conn.commit()
        return cursor.lastrowid or 0

    def get_pending_drafts(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM drafts WHERE status = 'pending' ORDER BY created_at"
        ).fetchall()
        return [dict(r) for r in rows]

    def get_approved_drafts(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM drafts WHERE status IN ('approved', 'edited') ORDER BY updated_at"
        ).fetchall()
        return [dict(r) for r in rows]

    def update_draft_status(self, draft_id: int, status: str, text: str | None = None) -> None:
        now = datetime.now().isoformat()
        if text:
            self.conn.execute(
                "UPDATE drafts SET status = ?, draft_text = ?, updated_at = ? WHERE id = ?",
                (status, text, now, draft_id),
            )
        else:
            self.conn.execute(
                "UPDATE drafts SET status = ?, updated_at = ? WHERE id = ?",
                (status, now, draft_id),
            )
        self.conn.commit()

    # -- posted comments -----------------------------------------------------

    def log_comment(self, post_id: str, comment_text: str) -> None:
        self.conn.execute(
            "INSERT INTO posted_comments (post_id, comment_text, posted_at) VALUES (?, ?, ?)",
            (post_id, comment_text, datetime.now().isoformat()),
        )
        self.conn.commit()

    def get_comments_since(self, since: datetime) -> int:
        row = self.conn.execute(
            "SELECT COUNT(*) as cnt FROM posted_comments WHERE posted_at >= ?",
            (since.isoformat(),),
        ).fetchone()
        return row["cnt"] if row else 0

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
