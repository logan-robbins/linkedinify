"""Load and validate YAML configuration."""

from __future__ import annotations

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
class WatchConfig:
    people: list[str] = field(default_factory=list)
    companies: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)


@dataclass
class LLMConfig:
    api_key_env: str = "ANTHROPIC_API_KEY"
    model: str = "claude-sonnet-4-6"
    comment_style: str = "professional and insightful, 1-2 sentences, no fluff"


@dataclass
class NotificationsConfig:
    desktop: bool = True
    terminal: bool = True
    sound: bool = True
    webhook_url: str | None = None


@dataclass
class Config:
    chrome: ChromeConfig = field(default_factory=ChromeConfig)
    monitoring: MonitoringConfig = field(default_factory=MonitoringConfig)
    watch: WatchConfig = field(default_factory=WatchConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    notifications: NotificationsConfig = field(default_factory=NotificationsConfig)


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
        watch=_build_dataclass(WatchConfig, raw.get("watch")),
        llm=_build_dataclass(LLMConfig, raw.get("llm")),
        notifications=_build_dataclass(NotificationsConfig, raw.get("notifications")),
    )
