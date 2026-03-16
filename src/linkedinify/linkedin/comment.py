"""Post a comment on a LinkedIn post via the Quill editor."""

from __future__ import annotations

import asyncio
import logging
import random
from typing import Any

from ..cdp.actions import click_element, type_text, smooth_scroll
from ..cdp.connection import CDPConnection
from .selectors import load_selectors, resolve_selector

log = logging.getLogger(__name__)


async def _scroll_to_post(conn: CDPConnection, post_index: int) -> None:
    """Scroll to bring the target post into view."""
    await conn.evaluate(f"""
        (() => {{
            const posts = document.querySelectorAll('div.feed-shared-update-v2');
            if (posts[{post_index}]) {{
                posts[{post_index}].scrollIntoView({{ behavior: 'smooth', block: 'center' }});
            }}
        }})()
    """)
    await asyncio.sleep(random.uniform(0.8, 1.5))


async def post_comment(
    conn: CDPConnection,
    post_selector: str,
    comment_text: str,
    selectors_data: dict[str, Any] | None = None,
) -> bool:
    """Submit a comment on a LinkedIn post.

    Steps:
    1. Click the comment button to open the editor
    2. Click into the Quill editor
    3. Type the comment with human-like delays
    4. Click submit

    Returns True on success.
    """
    if selectors_data is None:
        selectors_data = load_selectors()

    # Step 1: Click comment button
    comment_btn = await resolve_selector(conn, selectors_data, "comment", "comment_button")
    if not comment_btn:
        log.error("Could not find comment button")
        return False

    # Scope the comment button to the specific post
    scoped_btn = f"{post_selector} {comment_btn}"
    if not await click_element(conn, scoped_btn):
        log.error("Failed to click comment button: %s", scoped_btn)
        return False

    # Wait for editor to appear
    await asyncio.sleep(random.uniform(1.0, 2.0))

    # Step 2: Click into the editor
    editor_sel = await resolve_selector(conn, selectors_data, "comment", "comment_editor")
    if not editor_sel:
        log.error("Could not find comment editor")
        return False

    if not await click_element(conn, editor_sel):
        log.error("Failed to click comment editor: %s", editor_sel)
        return False

    await asyncio.sleep(random.uniform(0.3, 0.7))

    # Step 3: Type the comment
    await type_text(conn, comment_text)
    await asyncio.sleep(random.uniform(0.5, 1.5))

    # Step 4: Submit
    submit_sel = await resolve_selector(conn, selectors_data, "comment", "comment_submit")
    if not submit_sel:
        log.error("Could not find submit button")
        return False

    if not await click_element(conn, submit_sel):
        log.error("Failed to click submit button: %s", submit_sel)
        return False

    log.info("Comment posted successfully")
    return True
