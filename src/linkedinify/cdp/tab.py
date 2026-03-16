"""Discover Chrome tabs via the remote debugging HTTP endpoint."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import aiohttp

log = logging.getLogger(__name__)

DEFAULT_DEBUG_PORT = 9222


@dataclass
class TabInfo:
    id: str
    title: str
    url: str
    ws_url: str
    tab_type: str


async def discover_tabs(port: int = DEFAULT_DEBUG_PORT) -> list[TabInfo]:
    """GET http://localhost:{port}/json to enumerate open tabs."""
    endpoint = f"http://localhost:{port}/json"
    async with aiohttp.ClientSession() as session:
        async with session.get(endpoint) as resp:
            resp.raise_for_status()
            data: list[dict[str, Any]] = await resp.json()

    tabs = []
    for entry in data:
        ws_url = entry.get("webSocketDebuggerUrl")
        if not ws_url:
            continue
        tabs.append(
            TabInfo(
                id=entry.get("id", ""),
                title=entry.get("title", ""),
                url=entry.get("url", ""),
                ws_url=ws_url,
                tab_type=entry.get("type", "page"),
            )
        )
    log.info("Discovered %d tabs on port %d", len(tabs), port)
    return tabs


async def find_tab(url_substring: str, port: int = DEFAULT_DEBUG_PORT) -> TabInfo | None:
    """Find the first tab whose URL contains the given substring."""
    tabs = await discover_tabs(port)
    for tab in tabs:
        if url_substring in tab.url:
            return tab
    return None
