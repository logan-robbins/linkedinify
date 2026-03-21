"""Human-like browser actions: click, type, scroll with realistic delays."""

from __future__ import annotations

import asyncio
import random

from .connection import CDPConnection
from .dom import get_element_box, query_selector


async def click_element(conn: CDPConnection, selector: str) -> bool:
    """Click an element by CSS selector with human-like behavior.

    Returns True if the element was found and clicked.
    """
    node_id = await query_selector(conn, selector)
    if not node_id:
        return False

    box = await get_element_box(conn, node_id)
    if not box:
        return False

    # Add small random offset within the element to look human
    x = box["x"] + random.uniform(-box["width"] * 0.2, box["width"] * 0.2)
    y = box["y"] + random.uniform(-box["height"] * 0.2, box["height"] * 0.2)

    # Mouse move, then press, then release with micro-delays
    await conn.send("Input.dispatchMouseEvent", {
        "type": "mouseMoved", "x": x, "y": y,
    })
    await asyncio.sleep(random.uniform(0.05, 0.15))

    await conn.send("Input.dispatchMouseEvent", {
        "type": "mousePressed", "x": x, "y": y,
        "button": "left", "clickCount": 1,
    })
    await asyncio.sleep(random.uniform(0.05, 0.12))

    await conn.send("Input.dispatchMouseEvent", {
        "type": "mouseReleased", "x": x, "y": y,
        "button": "left", "clickCount": 1,
    })
    return True


async def type_text(conn: CDPConnection, text: str) -> None:
    """Type text character by character with human-like keystroke delays."""
    for char in text:
        await conn.send("Input.dispatchKeyEvent", {
            "type": "keyDown",
            "text": char,
            "key": char,
            "unmodifiedText": char,
        })
        await asyncio.sleep(random.uniform(0.03, 0.08))
        await conn.send("Input.dispatchKeyEvent", {
            "type": "keyUp",
            "key": char,
        })
        # Per-keystroke delay: 50-150ms, normally distributed
        delay = max(0.05, min(0.15, random.gauss(0.09, 0.025)))
        await asyncio.sleep(delay)


async def press_key(conn: CDPConnection, key: str) -> None:
    """Press a single key (e.g., 'Enter', 'Tab')."""
    await conn.send("Input.dispatchKeyEvent", {"type": "keyDown", "key": key})
    await asyncio.sleep(random.uniform(0.05, 0.1))
    await conn.send("Input.dispatchKeyEvent", {"type": "keyUp", "key": key})


async def smooth_scroll(conn: CDPConnection, pixels: int = 800) -> None:
    """Scroll the page with variable speed to appear human."""
    steps = random.randint(4, 8)
    per_step = pixels / steps
    for _ in range(steps):
        await conn.evaluate(f"window.scrollBy(0, {per_step})")
        await asyncio.sleep(random.uniform(0.08, 0.25))
