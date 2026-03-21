"""CLI entry point for linkedinify."""

from __future__ import annotations

import argparse
import asyncio
import logging

from .config import load_config
from .safety.db import Database


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="linkedinify",
        description="Monitor LinkedIn for new posts from specific people and companies",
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
    subparsers.add_parser("run", help="Start monitoring LinkedIn")

    # history — show notification log
    history_parser = subparsers.add_parser("history", help="Show recent notifications")
    history_parser.add_argument("-n", type=int, default=20, help="Number of entries")

    # check-selectors — validate DOM selectors
    subparsers.add_parser("check-selectors", help="Validate selectors against live LinkedIn page")

    args = parser.parse_args()

    level = logging.DEBUG if args.verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )

    config = load_config(args.config)

    if args.command == "run":
        _cmd_run(config)
    elif args.command == "history":
        _cmd_history(args)
    elif args.command == "check-selectors":
        _cmd_check_selectors(config)


def _cmd_run(config) -> None:
    from .engine.monitor import run_monitor
    print("Starting linkedinify monitor...")
    print(f"  Polling interval: {config.monitoring.base_interval_seconds}s "
          f"(+{config.monitoring.jitter_max_seconds}s jitter)")
    print(f"  Watching people: {config.watch.people}")
    print(f"  Watching companies: {config.watch.companies}")
    if config.watch.keywords:
        print(f"  Keyword filter: {config.watch.keywords}")
    print()
    try:
        asyncio.run(run_monitor(config))
    except KeyboardInterrupt:
        print("\nShutting down gracefully...")


def _cmd_history(args) -> None:
    db = Database()
    actions = db.get_recent_actions(args.n)
    if not actions:
        print("No notifications recorded yet.")
        db.close()
        return

    print(f"\nRecent activity (last {len(actions)}):")
    print(f"{'Timestamp':<20} {'Action':<20} Details")
    print("-" * 70)
    for a in actions:
        ts = a['timestamp'][:19] if a.get('timestamp') else '?'
        print(f"{ts:<20} {a['action']:<20} {a.get('details', '')[:50]}")
    print()
    db.close()


def _cmd_check_selectors(config) -> None:
    from .cdp.tab import find_linkedin_tabs
    from .linkedin.selectors import load_selectors
    from .cdp.connection import CDPConnection
    from .cdp.dom import query_selector

    async def _check():
        tabs = await find_linkedin_tabs(config.chrome.debug_port)
        if not tabs:
            print("ERROR: No LinkedIn tabs found in Chrome.")
            return

        tab = tabs[0]
        async with CDPConnection(tab.ws_url) as conn:
            selectors = load_selectors()
            print(f"\nValidating selectors against: {tab.title}")
            print(f"{'='*50}")

            for group_name, group in selectors.items():
                print(f"\n[{group_name}]")
                for key, chain in group.items():
                    found = False
                    working_sel = None
                    for sel in chain:
                        node_id = await query_selector(conn, sel)
                        if node_id:
                            found = True
                            working_sel = sel
                            break
                    status = "OK" if found else "FAILED"
                    icon = "+" if found else "!"
                    print(f"  [{icon}] {key}: {status}" + (f" ({working_sel})" if working_sel else ""))

            print()

    asyncio.run(_check())
