"""CLI dispatcher for ethio-cal (TUI, --bar JSON, and --notify alerts).

Textual is imported lazily inside ``main()`` only when launching the TUI so
``ethio-cal --bar`` and ``ethio-cal --notify`` stay fast and low-memory.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
from datetime import date
from pathlib import Path
from typing import Sequence

from ethio_cal.bar_widget import render_bar_json
from ethio_cal.calendar_engine import get_upcoming_holidays, today_ethiopian
from ethio_cal.db import EventStore


def collect_notifications(
    days_ahead: int = 3,
    db_path: str | Path | None = None,
    reference_date: date | None = None,
) -> list[tuple[str, str]]:
    """Build ``(title, body)`` desktop notification pairs for holidays and events."""
    alerts: list[tuple[str, str]] = []
    today_eth = today_ethiopian() if reference_date is None else None
    if today_eth is None:
        from ethio_cal.calendar_engine import gregorian_to_ethiopian

        today_eth = gregorian_to_ethiopian(reference_date)
    ref_greg = reference_date or date.today()

    for days_until, holiday in get_upcoming_holidays(days_ahead=days_ahead, today=today_eth):
        if days_until == 0:
            when = "Today"
        elif days_until == 1:
            when = "Tomorrow"
        else:
            when = f"In {days_until} days"
        title = f"{when}: {holiday.name_en}"
        body = (
            f"{holiday.name_am} · {holiday.eth_date.month_name_en} {holiday.eth_date.day}, "
            f"{holiday.eth_date.year} E.C. ({holiday.eth_date.to_gregorian().isoformat()})"
        )
        alerts.append((title, body))

    store = EventStore(db_path=db_path)
    for ev in store.get_upcoming_reminders(days_ahead=days_ahead, reference_date=ref_greg):
        delta = (date.fromisoformat(ev.greg_date) - ref_greg).days
        when = "Today" if delta == 0 else ("Tomorrow" if delta == 1 else f"In {delta} days")
        time_part = f" at {ev.reminder_time}" if ev.reminder_time else ""
        title = f"Reminder ({when}{time_part}): {ev.title}"
        body = (
            f"{ev.eth_date.month_name_en} {ev.eth_date.day}, {ev.eth_date.year} E.C."
            + (f" — {ev.notes}" if ev.notes else "")
        )
        alerts.append((title, body))

    return alerts


def send_notifications(
    days_ahead: int = 3,
    db_path: str | Path | None = None,
    dry_run: bool = False,
    reference_date: date | None = None,
) -> int:
    """Emit upcoming holiday/event notifications via ``notify-send``."""
    alerts = collect_notifications(
        days_ahead=days_ahead,
        db_path=db_path,
        reference_date=reference_date,
    )
    if not alerts:
        if dry_run:
            print("No upcoming holidays or reminders within window.")
        return 0

    notify_bin = shutil.which("notify-send")
    for title, body in alerts:
        if dry_run or notify_bin is None:
            print(f"[ethio-cal] {title} | {body}")
        else:
            subprocess.run(
                [notify_bin, "-a", "ethio-cal", "-u", "normal", title, body],
                check=False,
            )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ethio-cal",
        description="Ethiopian Calendar TUI, status bar JSON module, and reminder notifier.",
    )
    parser.add_argument(
        "--bar",
        action="store_true",
        help="Print single-line JSON for Waybar/Quickshell custom modules and exit.",
    )
    parser.add_argument(
        "--notify",
        action="store_true",
        help="Send desktop notifications for upcoming Ethiopian holidays and reminders.",
    )
    parser.add_argument(
        "--days-ahead",
        type=int,
        default=3,
        help="Lookahead window in days for --notify (default: 3).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print notifications instead of calling notify-send.",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=None,
        help="Override SQLite database path (default: ~/.local/share/ethio-cal/events.db).",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.bar:
        print(render_bar_json(db_path=args.db))
        return 0
    if args.notify:
        return send_notifications(
            days_ahead=args.days_ahead,
            db_path=args.db,
            dry_run=args.dry_run,
        )

    # Lazy import keeps --bar and --notify free of Textual startup overhead.
    from ethio_cal.app import run_tui

    run_tui(db_path=args.db)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
