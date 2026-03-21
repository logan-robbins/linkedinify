"""Match posts against watched people and companies."""

from __future__ import annotations

import logging

from ..config import WatchConfig
from ..linkedin.post import Post

log = logging.getLogger(__name__)


def _matches_people(post: Post, people: list[str]) -> bool:
    """Check if post author matches any watched person."""
    for person in people:
        if person.startswith("http") and person in post.author_url:
            return True
        if person.lower() in post.author.lower():
            return True
    return False


def _matches_companies(post: Post, companies: list[str]) -> bool:
    """Check if post author matches any watched company."""
    for company in companies:
        if company.startswith("http") and company in post.author_url:
            return True
        if company.lower() in post.author.lower():
            return True
    return False


def _matches_keywords(post: Post, keywords: list[str]) -> bool:
    """Check if post content contains any of the keywords."""
    content_lower = post.content.lower()
    return any(kw.lower() in content_lower for kw in keywords)


def matches_criteria(post: Post, config: WatchConfig) -> bool:
    """Check if a post is from a watched person or company.

    A post matches if:
    - The author matches any watched person OR company
    - AND (if keywords are set) the post contains at least one keyword
    """
    person_match = _matches_people(post, config.people) if config.people else False
    company_match = _matches_companies(post, config.companies) if config.companies else False

    if not person_match and not company_match:
        return False

    # Optional keyword filter
    if config.keywords:
        if not _matches_keywords(post, config.keywords):
            return False

    if person_match or company_match:
        log.info("Post matched: %s", post)

    return True
