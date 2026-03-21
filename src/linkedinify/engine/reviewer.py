"""LLM-powered post review and comment drafting.

Reviews scraped post content and drafts a suggested comment
the user can copy-paste when responding.
"""

from __future__ import annotations

import logging
import os

import anthropic

from ..config import LLMConfig
from ..linkedin.post import Post

log = logging.getLogger(__name__)


async def review_and_draft(post: Post, config: LLMConfig) -> str | None:
    """Review a post and draft a suggested comment.

    Returns the draft comment text, or None if generation fails.
    """
    api_key = os.environ.get(config.api_key_env)
    if not api_key:
        log.error("No API key in env var %s", config.api_key_env)
        return None

    client = anthropic.Anthropic(api_key=api_key)

    system_prompt = (
        f"You help the user respond quickly to LinkedIn posts. "
        f"Given a post, write a short comment the user can copy-paste. "
        f"Style: {config.comment_style}. "
        f"Write ONLY the comment text. No quotes, no preamble, no explanation."
    )

    user_prompt = (
        f"Draft a comment for this LinkedIn post:\n\n"
        f"Author: {post.author}\n"
        f"Content: {post.content}\n"
    )

    try:
        message = client.messages.create(
            model=config.model,
            max_tokens=256,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
        )
        draft = message.content[0].text.strip()
        log.info("Drafted comment (%d chars): %s", len(draft), draft[:80])
        return draft
    except Exception:
        log.exception("Failed to generate draft via Claude API")
        return None
