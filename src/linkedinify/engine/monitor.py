"""Main async polling loop — monitors LinkedIn for new posts and notifies."""

from __future__ import annotations

import asyncio
import logging
import time

from ..cdp.connection import CDPConnection
from ..cdp.dom import reload_page
from ..cdp.tab import find_linkedin_tabs
from ..config import Config
from ..linkedin.scraper import scrape_posts
from ..safety.db import Database
from ..safety.jitter import poll_jitter
from .matcher import matches_criteria
from .reviewer import review_and_draft

log = logging.getLogger(__name__)


async def run_monitor(config: Config) -> None:
    """Main monitoring loop.

    1. Discover all LinkedIn tabs the user has open
    2. For each tab: connect CDP → reload → scrape via DOM.* → disconnect
    3. Match posts against watched people/companies
    4. Notify on new matches
    """
    db = Database()
    session_start = time.time()
    max_seconds = config.monitoring.max_session_hours * 3600

    db.log_action("session_start", "Monitor started")

    cycle = 0
    try:
        while True:
            elapsed = time.time() - session_start
            if elapsed > max_seconds:
                log.info(
                    "Session max duration reached (%dh), shutting down",
                    config.monitoring.max_session_hours,
                )
                break

            cycle += 1
            log.info("--- Cycle %d ---", cycle)

            try:
                await _run_cycle(config, db)
            except Exception:
                log.exception("Error in monitoring cycle")

            interval = poll_jitter(
                config.monitoring.base_interval_seconds,
                config.monitoring.jitter_max_seconds,
            )
            log.info("Next cycle in %.0fs", interval)
            await asyncio.sleep(interval)

    finally:
        db.log_action("session_end", f"Completed {cycle} cycles")
        db.close()


async def _run_cycle(config: Config, db: Database) -> None:
    """Single monitoring cycle: reload tabs, scrape, match, notify."""

    tabs = await find_linkedin_tabs(config.chrome.debug_port)
    if not tabs:
        log.warning(
            "No LinkedIn tabs found. Open LinkedIn in Chrome with "
            "--remote-debugging-port=%d",
            config.chrome.debug_port,
        )
        return

    log.info("Found %d LinkedIn tab(s)", len(tabs))

    all_posts = []
    for tab in tabs:
        # Ephemeral connection: connect → reload → scrape → disconnect
        async with CDPConnection(tab.ws_url) as conn:
            await reload_page(conn)
            # Wait for page to load
            await asyncio.sleep(3)
            posts = await scrape_posts(conn)
            all_posts.extend(posts)

    log.info("Scraped %d total posts across %d tabs", len(all_posts), len(tabs))

    # Filter to unseen posts
    new_posts = []
    for post in all_posts:
        if not post.post_id:
            continue
        if db.is_seen(post.post_id):
            continue
        db.mark_seen(post.post_id, post.author, post.content)
        new_posts.append(post)

    log.info("New unseen posts: %d", len(new_posts))

    # Match against watched people/companies
    matched = [p for p in new_posts if matches_criteria(p, config.watch)]
    log.info("Matched posts: %d", len(matched))

    # Draft comments and notify for each match
    for post in matched:
        draft = await review_and_draft(post, config.llm)
        _notify(post, draft, config)
        db.log_action("notified", f"Post by {post.author}: {post.summary(80)}")


def _notify(post, draft: str | None, config: Config) -> None:
    """Send notification for a matching post, including draft comment."""
    title = f"New post from {post.author}"
    body = post.summary(200)
    if draft:
        body += f"\n\nSuggested comment:\n{draft}"

    if config.notifications.terminal:
        print(f"\n{'='*60}")
        print(f"  NEW POST from {post.author}")
        print(f"  {post.content[:300]}")
        if post.post_url:
            print(f"  URL: {post.post_url}")
        if draft:
            print(f"\n  SUGGESTED COMMENT:")
            print(f"  {draft}")
        print(f"{'='*60}\n")

    if config.notifications.desktop:
        _send_desktop_notification(title, body)

    if config.notifications.sound:
        print("\a", end="", flush=True)  # Terminal bell

    if config.notifications.webhook_url:
        _send_webhook(config.notifications.webhook_url, title, body)


def _send_desktop_notification(title: str, body: str) -> None:
    """Send a desktop notification."""
    try:
        import subprocess
        subprocess.run(["notify-send", title, body], capture_output=True, timeout=5)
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

        async def _post():
            async with aiohttp.ClientSession() as session:
                await session.post(url, json={"text": f"*{title}*\n{body}"})

        asyncio.get_event_loop().run_until_complete(_post())
    except Exception:
        log.exception("Failed to send webhook notification")
