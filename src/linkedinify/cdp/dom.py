"""DOM query and HTML extraction helpers over CDP.

Uses only DOM.* commands — no Runtime.evaluate, no JavaScript execution.
This eliminates the primary CDP detection vector (Runtime.enable side effects).
"""

from __future__ import annotations

from .connection import CDPConnection


async def get_document(conn: CDPConnection) -> int:
    """Return the root nodeId of the document."""
    doc = await conn.send("DOM.getDocument", {"depth": 0})
    return doc["root"]["nodeId"]


async def query_selector(conn: CDPConnection, selector: str) -> int | None:
    """Return the CDP nodeId for the first element matching the selector, or None."""
    root_id = await get_document(conn)
    result = await conn.send(
        "DOM.querySelector",
        {"nodeId": root_id, "selector": selector},
    )
    node_id = result.get("nodeId", 0)
    return node_id if node_id else None


async def query_selector_all(conn: CDPConnection, selector: str) -> list[int]:
    """Return nodeIds for all elements matching the selector."""
    root_id = await get_document(conn)
    result = await conn.send(
        "DOM.querySelectorAll",
        {"nodeId": root_id, "selector": selector},
    )
    return result.get("nodeIds", [])


async def get_outer_html(conn: CDPConnection, node_id: int) -> str:
    """Get the outer HTML of a node."""
    result = await conn.send("DOM.getOuterHTML", {"nodeId": node_id})
    return result.get("outerHTML", "")


async def reload_page(conn: CDPConnection) -> None:
    """Reload the current page (equivalent to F5)."""
    await conn.send("Page.reload")
