"""Scrape LinkedIn feed posts from the currently visible page."""

from __future__ import annotations

import logging
import re

from ..cdp.connection import CDPConnection
from .post import Post
from .selectors import load_selectors, get_selector_chain

log = logging.getLogger(__name__)


def _parse_likes(text: str) -> int:
    """Parse like count from strings like '1,234', '2K', '15K'."""
    if not text:
        return 0
    text = text.strip().replace(",", "")
    if text.upper().endswith("K"):
        return int(float(text[:-1]) * 1000)
    match = re.search(r"\d+", text)
    return int(match.group()) if match else 0


async def scrape_feed_posts(conn: CDPConnection) -> list[Post]:
    """Extract all visible posts from the LinkedIn feed.

    Uses JavaScript evaluation to scrape the DOM in a single call,
    which is faster and more reliable than multiple CDP round-trips.
    """
    selectors = load_selectors()

    # Build JS that uses the selector chains
    container_sel = get_selector_chain(selectors, "feed", "post_container")
    text_sel = get_selector_chain(selectors, "feed", "post_text")
    author_sel = get_selector_chain(selectors, "feed", "post_author")
    author_link_sel = get_selector_chain(selectors, "feed", "post_author_link")
    time_sel = get_selector_chain(selectors, "feed", "post_time")
    likes_sel = get_selector_chain(selectors, "feed", "post_likes")

    js = f"""
    (() => {{
        const containerSels = {container_sel!r};
        const textSels = {text_sel!r};
        const authorSels = {author_sel!r};
        const authorLinkSels = {author_link_sel!r};
        const timeSels = {time_sel!r};
        const likesSels = {likes_sel!r};

        function qsel(root, sels) {{
            for (const s of sels) {{
                const el = root.querySelector(s);
                if (el) return el;
            }}
            return null;
        }}

        let containers = [];
        for (const s of containerSels) {{
            containers = document.querySelectorAll(s);
            if (containers.length > 0) break;
        }}

        const posts = [];
        containers.forEach(c => {{
            const textEl = qsel(c, textSels);
            const authorEl = qsel(c, authorSels);
            const linkEl = qsel(c, authorLinkSels);
            const timeEl = qsel(c, timeSels);
            const likesEl = qsel(c, likesSels);

            posts.push({{
                content: textEl ? textEl.textContent.trim() : '',
                author: authorEl ? authorEl.textContent.trim() : '',
                author_url: linkEl ? linkEl.href : '',
                timestamp_text: timeEl ? timeEl.textContent.trim() : '',
                likes_text: likesEl ? likesEl.textContent.trim() : '',
                post_id: c.dataset.urn || c.getAttribute('data-urn') || '',
            }});
        }});
        return posts;
    }})()
    """

    raw_posts = await conn.evaluate(js)
    if not raw_posts:
        log.warning("No posts found in feed")
        return []

    posts = []
    for raw in raw_posts:
        posts.append(Post(
            author=raw.get("author", ""),
            author_url=raw.get("author_url", ""),
            content=raw.get("content", ""),
            likes=_parse_likes(raw.get("likes_text", "")),
            timestamp_text=raw.get("timestamp_text", ""),
            post_url=raw.get("author_url", ""),  # Will refine with activity URL
            post_id=raw.get("post_id", ""),
        ))

    log.info("Scraped %d posts from feed", len(posts))
    return posts
