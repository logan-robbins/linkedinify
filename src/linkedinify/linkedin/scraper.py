"""Scrape LinkedIn posts using only CDP DOM.* commands — no JavaScript execution.

Exports raw HTML via DOM.getOuterHTML, then parses locally in Python.
This leaves zero JS-level detection traces.
"""

from __future__ import annotations

import logging
import re
from html.parser import HTMLParser

from ..cdp.connection import CDPConnection
from ..cdp.dom import get_outer_html, query_selector_all
from .post import Post
from .selectors import get_selector_chain, load_selectors

log = logging.getLogger(__name__)


class _TextExtractor(HTMLParser):
    """Simple HTML parser that extracts visible text content."""

    def __init__(self) -> None:
        super().__init__()
        self._parts: list[str] = []
        self._skip = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style"):
            self._skip = True

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style"):
            self._skip = False

    def handle_data(self, data: str) -> None:
        if not self._skip:
            text = data.strip()
            if text:
                self._parts.append(text)

    def get_text(self) -> str:
        return " ".join(self._parts)


def extract_text(html: str) -> str:
    """Extract visible text from HTML using stdlib html.parser."""
    parser = _TextExtractor()
    parser.feed(html)
    return parser.get_text()


def _find_by_selector_in_html(html: str, attr_pattern: str) -> str:
    """Simple regex-based attribute extraction from HTML fragment."""
    match = re.search(attr_pattern, html)
    return match.group(1) if match else ""


def _parse_likes(text: str) -> int:
    """Parse like count from strings like '1,234', '2K', '15K'."""
    if not text:
        return 0
    text = text.strip().replace(",", "")
    if text.upper().endswith("K"):
        return int(float(text[:-1]) * 1000)
    match = re.search(r"\d+", text)
    return int(match.group()) if match else 0


def _extract_href(html: str) -> str:
    """Extract the first href value from an HTML fragment."""
    match = re.search(r'href=["\']([^"\']+)["\']', html)
    return match.group(1) if match else ""


def _extract_data_urn(html: str) -> str:
    """Extract data-urn attribute from an HTML element."""
    match = re.search(r'data-urn=["\']([^"\']+)["\']', html)
    return match.group(1) if match else ""


async def _find_sub_element(
    conn: CDPConnection, parent_html: str, parent_node_id: int, selector_chain: list[str]
) -> str:
    """Try to find a sub-element within a parent node using selector fallbacks.

    Returns the outer HTML of the matched sub-element, or empty string.
    """
    for selector in selector_chain:
        try:
            result = await conn.send(
                "DOM.querySelector",
                {"nodeId": parent_node_id, "selector": selector},
            )
            child_id = result.get("nodeId", 0)
            if child_id:
                return await get_outer_html(conn, child_id)
        except Exception:
            continue
    return ""


async def scrape_posts(conn: CDPConnection) -> list[Post]:
    """Scrape visible posts from the current LinkedIn page.

    Uses only DOM.* CDP commands:
    1. DOM.querySelectorAll to find post containers
    2. DOM.querySelector to find sub-elements within each post
    3. DOM.getOuterHTML to export raw HTML
    4. Python html.parser to extract text/data locally
    """
    selectors = load_selectors()

    container_chain = get_selector_chain(selectors, "feed", "post_container")
    text_chain = get_selector_chain(selectors, "feed", "post_text")
    author_chain = get_selector_chain(selectors, "feed", "post_author")
    author_link_chain = get_selector_chain(selectors, "feed", "post_author_link")
    time_chain = get_selector_chain(selectors, "feed", "post_time")
    likes_chain = get_selector_chain(selectors, "feed", "post_likes")

    # Find post containers using fallback selectors
    container_ids: list[int] = []
    for selector in container_chain:
        container_ids = await query_selector_all(conn, selector)
        if container_ids:
            log.debug("Found %d posts with selector: %s", len(container_ids), selector)
            break

    if not container_ids:
        log.warning("No posts found on page")
        return []

    posts: list[Post] = []
    for node_id in container_ids:
        try:
            # Get the container HTML for data-urn extraction
            container_html = await get_outer_html(conn, node_id)
            post_id = _extract_data_urn(container_html)

            # Extract sub-elements
            text_html = await _find_sub_element(conn, container_html, node_id, text_chain)
            author_html = await _find_sub_element(conn, container_html, node_id, author_chain)
            link_html = await _find_sub_element(conn, container_html, node_id, author_link_chain)
            time_html = await _find_sub_element(conn, container_html, node_id, time_chain)
            likes_html = await _find_sub_element(conn, container_html, node_id, likes_chain)

            posts.append(Post(
                author=extract_text(author_html),
                author_url=_extract_href(link_html),
                content=extract_text(text_html),
                likes=_parse_likes(extract_text(likes_html)),
                timestamp_text=extract_text(time_html),
                post_url=_extract_href(link_html),
                post_id=post_id,
            ))
        except Exception:
            log.debug("Failed to parse post node %d, skipping", node_id)
            continue

    log.info("Scraped %d posts from page", len(posts))
    return posts
