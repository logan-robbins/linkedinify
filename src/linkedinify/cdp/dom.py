"""DOM query and HTML extraction helpers over CDP."""

from __future__ import annotations

from typing import Any

from .connection import CDPConnection


async def query_selector(conn: CDPConnection, selector: str) -> int | None:
    """Return the CDP nodeId for the first element matching the selector, or None."""
    doc = await conn.send("DOM.getDocument", {"depth": 0})
    root_id = doc["root"]["nodeId"]
    result = await conn.send(
        "DOM.querySelector",
        {"nodeId": root_id, "selector": selector},
    )
    node_id = result.get("nodeId", 0)
    return node_id if node_id else None


async def query_selector_all(conn: CDPConnection, selector: str) -> list[int]:
    """Return nodeIds for all elements matching the selector."""
    doc = await conn.send("DOM.getDocument", {"depth": 0})
    root_id = doc["root"]["nodeId"]
    result = await conn.send(
        "DOM.querySelectorAll",
        {"nodeId": root_id, "selector": selector},
    )
    return result.get("nodeIds", [])


async def get_outer_html(conn: CDPConnection, node_id: int) -> str:
    """Get the outer HTML of a node."""
    result = await conn.send("DOM.getOuterHTML", {"nodeId": node_id})
    return result.get("outerHTML", "")


async def get_text_content(conn: CDPConnection, selector: str) -> str | None:
    """Get text content of the first element matching the selector via JS."""
    return await conn.evaluate(
        f"document.querySelector({selector!r})?.textContent?.trim() ?? null"
    )


async def get_element_box(conn: CDPConnection, node_id: int) -> dict[str, Any] | None:
    """Get the bounding box model for a node (for click targeting)."""
    result = await conn.send("DOM.getBoxModel", {"nodeId": node_id})
    model = result.get("model")
    if not model:
        return None
    # content quad: [x1,y1, x2,y2, x3,y3, x4,y4]
    content = model["content"]
    return {
        "x": (content[0] + content[2]) / 2,
        "y": (content[1] + content[5]) / 2,
        "width": content[2] - content[0],
        "height": content[5] - content[1],
    }


async def scroll_page(conn: CDPConnection, pixels: int = 800) -> None:
    """Scroll the page down by the given number of pixels."""
    await conn.evaluate(f"window.scrollBy(0, {pixels})")


async def get_page_html(conn: CDPConnection) -> str:
    """Get the full page HTML."""
    return await conn.evaluate("document.documentElement.outerHTML") or ""
