"""Main async polling loop — the heart of linkedinify."""

from __future__ import annotations

import asyncio
import logging
import time

from ..cdp.actions import smooth_scroll
from ..cdp.connection import CDPConnection
from ..cdp.tab import find_tab
from ..config import Config
from ..linkedin.comment import post_comment
from ..linkedin.feed import scrape_feed_posts
from ..linkedin.selectors import clear_cache
from ..safety.db import Database
from ..safety.jitter import action_delay, poll_jitter, scroll_delay
from ..safety.rate_limiter import RateLimiter
from .drafts import generate_draft, notify_new_draft, process_new_posts
from .matcher import matches_criteria

log = logging.getLogger(__name__)


async def run_monitor(config: Config) -> None:
    """Main monitoring loop.

    1. Connect to LinkedIn tab in Chrome
    2. Poll feed at jittered intervals
    3. Match posts against criteria
    4. Generate drafts for matching posts
    5. Post approved drafts
    """
    db = Database()
    rate_limiter = RateLimiter(config.safety, db)
    session_start = time.time()
    max_seconds = config.monitoring.max_session_hours * 3600

    # Find and connect to LinkedIn tab
    tab = await find_tab("linkedin.com", config.chrome.debug_port)
    if not tab:
        log.error(
            "No LinkedIn tab found. Open LinkedIn in Chrome and ensure "
            "remote debugging is enabled at chrome://inspect/#remote-debugging"
        )
        return

    conn = CDPConnection(tab.ws_url)
    await conn.connect()
    db.log_action("session_start", f"Connected to tab: {tab.title}")

    try:
        cycle = 0
        while True:
            # Session timeout check
            elapsed = time.time() - session_start
            if elapsed > max_seconds:
                log.info("Session max duration reached (%dh), shutting down", config.monitoring.max_session_hours)
                break

            cycle += 1
            log.info("--- Cycle %d ---", cycle)

            try:
                await _run_cycle(conn, config, db, rate_limiter)
            except ConnectionError:
                log.warning("Connection lost, attempting reconnect")
                clear_cache()
                await conn.reconnect()
                continue
            except Exception:
                log.exception("Error in monitoring cycle")

            # Sleep with jitter before next cycle
            interval = poll_jitter(
                config.monitoring.base_interval_seconds,
                config.monitoring.jitter_max_seconds,
            )
            log.info("Next cycle in %.0fs", interval)
            await asyncio.sleep(interval)

    finally:
        await conn.close()
        db.log_action("session_end", f"Completed {cycle} cycles")
        db.close()


async def _run_cycle(
    conn: CDPConnection,
    config: Config,
    db: Database,
    rate_limiter: RateLimiter,
) -> None:
    """Single monitoring cycle: scrape, match, draft, post approved."""

    # Navigate to feed if not already there
    current_url = await conn.evaluate("window.location.href")
    if "linkedin.com/feed" not in (current_url or ""):
        await conn.evaluate("window.location.href = 'https://www.linkedin.com/feed/'")
        await asyncio.sleep(3)

    # Scroll to load more posts
    for _ in range(3):
        await smooth_scroll(conn, pixels=800)
        await asyncio.sleep(scroll_delay())

    # Scrape posts
    posts = await scrape_feed_posts(conn)
    log.info("Found %d posts in feed", len(posts))

    # Filter to unseen posts
    new_posts = process_new_posts(posts, db, config.comments, config.notifications)
    log.info("New unseen posts: %d", len(new_posts))

    # Match against criteria
    matched = [p for p in new_posts if matches_criteria(p, config.matching)]
    log.info("Matched posts: %d", len(matched))

    # Generate drafts for matched posts
    for post in matched:
        await asyncio.sleep(action_delay())

        draft_text = await generate_draft(post, config.comments)
        if draft_text:
            db.save_draft(post.post_id, post.author, post.content, draft_text)
            db.log_action("draft_created", f"Post by {post.author}: {draft_text[:80]}")
            notify_new_draft(post, draft_text, config.notifications)

    # Post any approved drafts
    approved = db.get_approved_drafts()
    for draft in approved:
        allowed, reason = rate_limiter.can_comment()
        if not allowed:
            log.info("Rate limited: %s", reason)
            break

        if config.safety.dry_run:
            log.info("[DRY RUN] Would post comment on %s: %s", draft["post_id"], draft["draft_text"][:80])
            db.update_draft_status(draft["id"], "posted")
            continue

        # Find the post in the DOM and comment
        post_sel = f"div[data-urn='{draft['post_id']}']"
        success = await post_comment(conn, post_sel, draft["draft_text"])
        if success:
            db.log_comment(draft["post_id"], draft["draft_text"])
            db.update_draft_status(draft["id"], "posted")
            rate_limiter.record_comment()
            db.log_action("comment_posted", f"On {draft['post_id']}: {draft['draft_text'][:80]}")
            log.info("Comment posted on %s", draft["post_id"])
        else:
            log.warning("Failed to post comment on %s", draft["post_id"])

        await asyncio.sleep(action_delay())
