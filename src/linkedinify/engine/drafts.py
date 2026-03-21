"""Draft comment generation (Claude API) and approval queue management."""

from __future__ import annotations

import logging
import subprocess
import sys
from typing import Any

import anthropic

from ..config import CommentsConfig, NotificationsConfig
from ..linkedin.post import Post
from ..safety.db import Database

log = logging.getLogger(__name__)


async def generate_draft(post: Post, config: CommentsConfig) -> str | None:
    """Generate a comment draft using the Claude API.

    Returns the draft text, or None if generation fails.
    """
    api_key = config.api_key
    if not api_key:
        log.error("No API key found in env var %s", config.anthropic_api_key_env)
        return None

    client = anthropic.Anthropic(api_key=api_key)

    system_prompt = (
        f"You are helping the user draft a LinkedIn comment. "
        f"Style: {config.style}. "
        f"Write ONLY the comment text, nothing else. No quotes, no preamble. "
        f"The comment should be genuine, add value, and feel natural."
    )

    user_prompt = (
        f"Write a comment for this LinkedIn post:\n\n"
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
        log.info("Generated draft: %s", draft[:80])
        return draft
    except Exception:
        log.exception("Failed to generate draft via Claude API")
        return None


def notify_new_draft(
    post: Post,
    draft_text: str,
    notif_config: NotificationsConfig,
) -> None:
    """Notify the user that a new draft is ready for review."""
    title = "Linkedinify: New Draft Ready"
    body = f"Post by {post.author}: {post.summary(80)}\nDraft: {draft_text[:100]}"

    if notif_config.terminal:
        print(f"\n{'='*60}")
        print(f"  NEW DRAFT READY FOR REVIEW")
        print(f"  Post by: {post.author}")
        print(f"  Post: {post.summary(100)}")
        print(f"  Draft: {draft_text}")
        print(f"  Run: linkedinify drafts")
        print(f"{'='*60}\n")

    if notif_config.desktop:
        _send_desktop_notification(title, body)

    if notif_config.webhook_url:
        _send_webhook(notif_config.webhook_url, title, body)


def _send_desktop_notification(title: str, body: str) -> None:
    """Send a desktop notification via notify-send (Linux) or plyer."""
    try:
        # Try native notify-send first (Linux)
        subprocess.run(
            ["notify-send", title, body],
            capture_output=True,
            timeout=5,
        )
    except FileNotFoundError:
        try:
            from plyer import notification
            notification.notify(title=title, message=body, timeout=10)
        except Exception:
            log.debug("Desktop notification unavailable")


def _send_webhook(url: str, title: str, body: str) -> None:
    """Send notification to a webhook (Slack/Discord compatible)."""
    try:
        import aiohttp
        import asyncio

        async def _post():
            async with aiohttp.ClientSession() as session:
                await session.post(url, json={"text": f"*{title}*\n{body}"})

        asyncio.get_event_loop().run_until_complete(_post())
    except Exception:
        log.exception("Failed to send webhook notification")


def process_new_posts(
    posts: list[Post],
    db: Database,
    comments_config: CommentsConfig,
    notif_config: NotificationsConfig,
) -> list[Post]:
    """Filter to unseen posts only, for use by the monitor loop.

    Returns posts that haven't been seen before. The caller is responsible
    for matching criteria — this only handles deduplication.
    """
    new_posts = []
    for post in posts:
        if not post.post_id:
            continue
        if db.is_seen(post.post_id):
            continue
        db.mark_seen(post.post_id, post.author, post.content)
        new_posts.append(post)
    return new_posts
