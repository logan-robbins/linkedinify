"""CLI entry point for linkedinify."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

from .config import load_config
from .safety.db import Database


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="linkedinify",
        description="Monitor LinkedIn feed and draft comments for approval",
    )
    parser.add_argument(
        "-c", "--config",
        default="config.yaml",
        help="Path to config YAML file (default: config.yaml)",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Enable debug logging",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    # run — start the monitoring daemon
    subparsers.add_parser("run", help="Start monitoring LinkedIn feed")

    # drafts — manage pending drafts
    drafts_parser = subparsers.add_parser("drafts", help="Review pending comment drafts")
    drafts_parser.add_argument("--approve", type=int, metavar="ID", help="Approve a draft by ID")
    drafts_parser.add_argument("--reject", type=int, metavar="ID", help="Reject a draft by ID")
    drafts_parser.add_argument(
        "--edit", type=int, metavar="ID",
        help="Edit a draft by ID (reads new text from stdin)",
    )

    # history — show action log
    history_parser = subparsers.add_parser("history", help="Show recent actions")
    history_parser.add_argument("-n", type=int, default=20, help="Number of entries")

    # check-selectors — validate DOM selectors
    subparsers.add_parser("check-selectors", help="Validate selectors against live LinkedIn page")

    # status — show rate limit status
    subparsers.add_parser("status", help="Show rate limit status")

    args = parser.parse_args()

    # Logging
    level = logging.DEBUG if args.verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )

    config = load_config(args.config)

    if args.command == "run":
        _cmd_run(config)
    elif args.command == "drafts":
        _cmd_drafts(args)
    elif args.command == "history":
        _cmd_history(args)
    elif args.command == "check-selectors":
        _cmd_check_selectors(config)
    elif args.command == "status":
        _cmd_status(config)


def _cmd_run(config) -> None:
    from .engine.monitor import run_monitor
    print("Starting linkedinify monitor...")
    print(f"  Polling interval: {config.monitoring.base_interval_seconds}s "
          f"(+{config.monitoring.jitter_max_seconds}s jitter)")
    print(f"  Dry run: {config.safety.dry_run}")
    print(f"  Topics: {config.matching.topics}")
    print(f"  Authors: {config.matching.authors}")
    print()
    try:
        asyncio.run(run_monitor(config))
    except KeyboardInterrupt:
        print("\nShutting down gracefully...")


def _cmd_drafts(args) -> None:
    db = Database()

    if args.approve:
        db.update_draft_status(args.approve, "approved")
        print(f"Draft #{args.approve} approved. Will be posted on next cycle.")
        db.close()
        return

    if args.reject:
        db.update_draft_status(args.reject, "rejected")
        print(f"Draft #{args.reject} rejected.")
        db.close()
        return

    if args.edit:
        print("Enter new comment text (Ctrl+D to finish):")
        new_text = sys.stdin.read().strip()
        if new_text:
            db.update_draft_status(args.edit, "edited", new_text)
            print(f"Draft #{args.edit} updated and marked for posting.")
        else:
            print("No text provided, draft unchanged.")
        db.close()
        return

    # Show pending drafts
    drafts = db.get_pending_drafts()
    if not drafts:
        print("No pending drafts.")
        db.close()
        return

    print(f"\n{'='*70}")
    print(f"  PENDING DRAFTS ({len(drafts)})")
    print(f"{'='*70}")
    for d in drafts:
        print(f"\n  Draft #{d['id']}  |  Created: {d['created_at']}")
        print(f"  Post by: {d['post_author']}")
        post_preview = (d['post_content'] or '')[:120]
        print(f"  Post: {post_preview}...")
        print(f"  Draft comment: {d['draft_text']}")
        print(f"  ---")
        print(f"  Actions: linkedinify drafts --approve {d['id']}")
        print(f"           linkedinify drafts --reject {d['id']}")
        print(f"           linkedinify drafts --edit {d['id']}")
    print()

    db.close()


def _cmd_history(args) -> None:
    db = Database()
    actions = db.get_recent_actions(args.n)
    if not actions:
        print("No actions recorded yet.")
        db.close()
        return

    print(f"\nRecent actions (last {len(actions)}):")
    print(f"{'Timestamp':<20} {'Action':<20} Details")
    print("-" * 70)
    for a in actions:
        ts = a['timestamp'][:19] if a.get('timestamp') else '?'
        print(f"{ts:<20} {a['action']:<20} {a.get('details', '')[:50]}")
    print()
    db.close()


def _cmd_check_selectors(config) -> None:
    from .cdp.tab import find_tab
    from .linkedin.selectors import load_selectors, resolve_selector
    from .cdp.connection import CDPConnection

    async def _check():
        tab = await find_tab("linkedin.com", config.chrome.debug_port)
        if not tab:
            print("ERROR: No LinkedIn tab found in Chrome.")
            return

        conn = CDPConnection(tab.ws_url)
        await conn.connect()

        selectors = load_selectors()
        print(f"\nValidating selectors against: {tab.title}")
        print(f"{'='*50}")

        for group_name, group in selectors.items():
            print(f"\n[{group_name}]")
            for key in group:
                sel = await resolve_selector(conn, selectors, group_name, key)
                status = "OK" if sel else "FAILED"
                icon = "+" if sel else "!"
                print(f"  [{icon}] {key}: {status}" + (f" ({sel})" if sel else ""))

        await conn.close()
        print()

    asyncio.run(_check())


def _cmd_status(config) -> None:
    from .safety.rate_limiter import RateLimiter
    db = Database()
    limiter = RateLimiter(config.safety, db)
    status = limiter.status()
    print(f"\nRate limit status:")
    print(f"  Hourly:  {status['hourly_used']}/{status['hourly_max']}")
    print(f"  Daily:   {status['daily_used']}/{status['daily_max']}")
    print()
    db.close()
