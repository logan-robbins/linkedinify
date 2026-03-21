"""Rate limiting to prevent excessive commenting."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

from ..config import SafetyConfig
from .db import Database

log = logging.getLogger(__name__)


class RateLimiter:
    def __init__(self, config: SafetyConfig, db: Database) -> None:
        self.config = config
        self.db = db
        self._last_comment_time: datetime | None = None

    def can_comment(self) -> tuple[bool, str]:
        """Check if we're allowed to post a comment right now.

        Returns (allowed, reason).
        """
        now = datetime.now()

        # Cooldown check
        if self._last_comment_time:
            elapsed = (now - self._last_comment_time).total_seconds()
            if elapsed < self.config.min_cooldown_seconds:
                remaining = int(self.config.min_cooldown_seconds - elapsed)
                return False, f"Cooldown: {remaining}s remaining"

        # Hourly cap
        hour_ago = now - timedelta(hours=1)
        hourly_count = self.db.get_comments_since(hour_ago)
        if hourly_count >= self.config.max_comments_per_hour:
            return False, f"Hourly cap reached: {hourly_count}/{self.config.max_comments_per_hour}"

        # Daily cap
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        daily_count = self.db.get_comments_since(today_start)
        if daily_count >= self.config.max_comments_per_day:
            return False, f"Daily cap reached: {daily_count}/{self.config.max_comments_per_day}"

        return True, "OK"

    def record_comment(self) -> None:
        """Record that a comment was just posted."""
        self._last_comment_time = datetime.now()

    def status(self) -> dict[str, int | str]:
        """Get current rate limit status."""
        now = datetime.now()
        hour_ago = now - timedelta(hours=1)
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

        return {
            "hourly_used": self.db.get_comments_since(hour_ago),
            "hourly_max": self.config.max_comments_per_hour,
            "daily_used": self.db.get_comments_since(today_start),
            "daily_max": self.config.max_comments_per_day,
        }
