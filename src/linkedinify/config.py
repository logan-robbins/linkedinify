"""Load and validate YAML configuration."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass
class ChromeConfig:
    debug_port: int = 9222


@dataclass
class MonitoringConfig:
    base_interval_seconds: int = 120
    jitter_max_seconds: int = 60
    max_session_hours: int = 8


@dataclass
class MatchingConfig:
    mode: str = "any"  # "any" or "all"
    topics: list[str] = field(default_factory=list)
    authors: list[str] = field(default_factory=list)
    min_recency_minutes: int = 60


@dataclass
class CommentsConfig:
    style: str = "professional and insightful, 1-2 sentences"
    anthropic_api_key_env: str = "ANTHROPIC_API_KEY"
    model: str = "claude-sonnet-4-6"

    @property
    def api_key(self) -> str | None:
        return os.environ.get(self.anthropic_api_key_env)


@dataclass
class NotificationsConfig:
    desktop: bool = True
    terminal: bool = True
    webhook_url: str | None = None


@dataclass
class SafetyConfig:
    max_comments_per_day: int = 15
    max_comments_per_hour: int = 3
    min_cooldown_seconds: int = 300
    dry_run: bool = False


@dataclass
class Config:
    chrome: ChromeConfig = field(default_factory=ChromeConfig)
    monitoring: MonitoringConfig = field(default_factory=MonitoringConfig)
    matching: MatchingConfig = field(default_factory=MatchingConfig)
    comments: CommentsConfig = field(default_factory=CommentsConfig)
    notifications: NotificationsConfig = field(default_factory=NotificationsConfig)
    safety: SafetyConfig = field(default_factory=SafetyConfig)


def _build_dataclass(cls: type, data: dict[str, Any] | None) -> Any:
    """Build a dataclass from a dict, ignoring unknown keys."""
    if not data:
        return cls()
    valid_fields = {f.name for f in cls.__dataclass_fields__.values()}
    filtered = {k: v for k, v in data.items() if k in valid_fields}
    return cls(**filtered)


def load_config(path: Path | str | None = None) -> Config:
    """Load configuration from a YAML file."""
    if path is None:
        path = Path("config.yaml")
    path = Path(path)

    if not path.exists():
        return Config()

    with open(path) as f:
        raw = yaml.safe_load(f) or {}

    return Config(
        chrome=_build_dataclass(ChromeConfig, raw.get("chrome")),
        monitoring=_build_dataclass(MonitoringConfig, raw.get("monitoring")),
        matching=_build_dataclass(MatchingConfig, raw.get("matching")),
        comments=_build_dataclass(CommentsConfig, raw.get("comments")),
        notifications=_build_dataclass(NotificationsConfig, raw.get("notifications")),
        safety=_build_dataclass(SafetyConfig, raw.get("safety")),
    )
