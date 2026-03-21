"""Load selectors from YAML and resolve with fallback chains."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import yaml

from ..cdp.connection import CDPConnection
from ..cdp.dom import query_selector

log = logging.getLogger(__name__)

# Cache of which selector worked for each key during this session
_selector_cache: dict[str, str] = {}


def load_selectors(path: Path | None = None) -> dict[str, Any]:
    """Load selectors.yaml from the given path or default location."""
    if path is None:
        path = Path(__file__).resolve().parents[3] / "selectors.yaml"
    with open(path) as f:
        return yaml.safe_load(f)


def get_selector_chain(selectors: dict[str, Any], group: str, key: str) -> list[str]:
    """Get the list of selectors to try for a given group.key."""
    chain = selectors.get(group, {}).get(key, [])
    if isinstance(chain, str):
        return [chain]
    return chain


async def resolve_selector(
    conn: CDPConnection,
    selectors: dict[str, Any],
    group: str,
    key: str,
) -> str | None:
    """Try each selector in the fallback chain, return the first that matches.

    Caches the result for the session so subsequent calls are fast.
    """
    cache_key = f"{group}.{key}"
    if cache_key in _selector_cache:
        return _selector_cache[cache_key]

    chain = get_selector_chain(selectors, group, key)
    for i, selector in enumerate(chain):
        node_id = await query_selector(conn, selector)
        if node_id:
            if i > 0:
                log.warning(
                    "Selector %s: primary failed, using fallback #%d: %s",
                    cache_key, i, selector,
                )
            _selector_cache[cache_key] = selector
            return selector

    log.error("No working selector found for %s", cache_key)
    return None


def clear_cache() -> None:
    """Clear the selector cache (e.g., on page navigation)."""
    _selector_cache.clear()
