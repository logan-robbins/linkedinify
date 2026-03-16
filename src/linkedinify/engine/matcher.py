"""Filter posts against configured matching criteria."""

from __future__ import annotations

import logging
import re

from ..config import MatchingConfig
from ..linkedin.post import Post

log = logging.getLogger(__name__)


def _matches_topics(post: Post, topics: list[str]) -> bool:
    """Check if post content mentions any of the configured topics."""
    content_lower = post.content.lower()
    for topic in topics:
        if re.search(re.escape(topic.lower()), content_lower):
            return True
    return False


def _matches_authors(post: Post, authors: list[str]) -> bool:
    """Check if post author matches any configured author name or URL."""
    for author in authors:
        # Match by profile URL
        if author.startswith("http") and author in post.author_url:
            return True
        # Match by display name (case-insensitive substring)
        if author.lower() in post.author.lower():
            return True
    return False


def matches_criteria(post: Post, config: MatchingConfig) -> bool:
    """Check if a post matches the configured criteria.

    mode="any": at least one criterion must match
    mode="all": all specified criteria must match
    """
    results: list[bool] = []

    if config.topics:
        results.append(_matches_topics(post, config.topics))
    if config.authors:
        results.append(_matches_authors(post, config.authors))

    if not results:
        # No criteria configured — match nothing
        return False

    if config.mode == "all":
        matched = all(results)
    else:
        matched = any(results)

    if matched:
        log.info("Post matched: %s", post)

    return matched
