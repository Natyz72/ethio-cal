"""Standalone status bar JSON generator for Waybar and Quickshell modules.

Never imports Textual so bar polling stays fast and lightweight.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from ethio_cal.calendar_engine import (
    format_date_banner,
    get_day_details,
    get_time_display,
    gregorian_to_ethiopian,
    today_ethiopian,
)
from ethio_cal.db import EventStore


def build_bar_payload(
    now: datetime | None = None,
    db_path: str | Path | None = None,
) -> dict[str, str]:
    """Return a Waybar/Quickshell custom module JSON payload."""
    dt = now or datetime.now()
    eth = gregorian_to_ethiopian(dt.date()) if now is not None else today_ethiopian()
    am_line, en_line, greg_line = format_date_banner(eth)
    clock = get_time_display(dt)
    holidays, fastings = get_day_details(eth)

    events = EventStore(db_path=db_path).get_events_for_date(eth)

    tooltip_lines = [
        am_line,
        f"{en_line} (E.C.)",
        greg_line,
        f"Time: {clock.eth_text_am_geez} ({clock.eth_text_en}) · {clock.local_text_24h}",
    ]

    if holidays:
        hol_summary = ", ".join(f"{h.name_en} ({h.name_am})" for h in holidays)
        tooltip_lines.append(f"Holiday: {hol_summary}")

    if fastings:
        fast_summary = ", ".join(f.name_en for f in fastings)
        tooltip_lines.append(f"Fasting: {fast_summary}")

    if events:
        tooltip_lines.append(f"Events ({len(events)}):")
        for ev in events[:5]:
            time_prefix = f"{ev.reminder_time} " if ev.reminder_time else ""
            tooltip_lines.append(f"• {time_prefix}{ev.title}")
        if len(events) > 5:
            tooltip_lines.append(f"  +{len(events) - 5} more")

    # Priority CSS class for Waybar / Quickshell styling
    if holidays:
        css_class = "holiday"
    elif events:
        css_class = "event"
    elif fastings:
        css_class = "fasting"
    else:
        css_class = "today"

    return {
        "text": eth.short_am_geez(),
        "tooltip": "\n".join(tooltip_lines),
        "class": css_class,
    }


def render_bar_json(
    now: datetime | None = None,
    db_path: str | Path | None = None,
) -> str:
    """Serialize the bar payload as clean single-line UTF-8 JSON."""
    payload = build_bar_payload(now=now, db_path=db_path)
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
