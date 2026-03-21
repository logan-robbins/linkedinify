"""Discover Chrome tabs via the remote debugging HTTP endpoint."""

from __future__ import annotations

import logging
from dataclasses import dataclass

import aiohttp

log = logging.getLogger(__name__)


@dataclass
class Tab:
    title: str
    url: str
    ws_url: str


async def find_linkedin_tabs(port: int = 9222) -> list[Tab]:
    """Find all LinkedIn tabs open in Chrome.

    Queries the Chrome remote debugging endpoint to discover tabs
    with LinkedIn URLs.
    """
    endpoint = f"http://localhost:{port}/json"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(endpoint) as resp:
                tabs_data = await resp.json()
    except Exception:
        log.error("Cannot connect to Chrome at port %d. Is --remote-debugging-port=%d set?", port, port)
        return []

    linkedin_tabs = []
    for tab_data in tabs_data:
        url = tab_data.get("url", "")
        if "linkedin.com" in url and tab_data.get("webSocketDebuggerUrl"):
            linkedin_tabs.append(Tab(
                title=tab_data.get("title", ""),
                url=url,
                ws_url=tab_data["webSocketDebuggerUrl"],
            ))

    return linkedin_tabs
