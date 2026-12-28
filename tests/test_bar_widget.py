"""Unit tests for bar_widget JSON output, lazy Textual import, and --notify."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

from ethio_cal.bar_widget import build_bar_payload, render_bar_json
from ethio_cal.calendar_engine import EthDate
from ethio_cal.cli import collect_notifications, main
from ethio_cal.db import EventStore


def test_bar_payload_and_single_line_json(tmp_path: Path) -> None:
    db = tmp_path / "events.db"
    store = EventStore(db_path=db)
    store.add_event(EthDate(2019, 4, 19), title="Team Sync", reminder_enabled=True, reminder_time="10:00")

    line = render_bar_json(now=datetime(2026, 12, 28, 14, 55), db_path=db)
    assert "\n" not in line
    parsed = json.loads(line)
    assert parsed["text"] == "ታህሳስ ፲፱"
    assert "Tahsas 19 2019" in parsed["tooltip"]
    assert "December 28, 2026" in parsed["tooltip"]
    assert "Team Sync" in parsed["tooltip"]
    assert "Tsome Nebiyat" in parsed["tooltip"]
    assert parsed["class"] == "event"


def test_bar_holiday_class(tmp_path: Path) -> None:
    db = tmp_path / "events.db"
    payload = build_bar_payload(now=datetime(2027, 1, 7, 9, 0), db_path=db)
    assert payload["text"] == "ታህሳስ ፳፱"
    assert payload["class"] == "holiday"
    assert "Genna" in payload["tooltip"]


def test_bar_cli_does_not_import_textual(tmp_path: Path) -> None:
    db = tmp_path / "events.db"
    env = dict(os.environ)
    env["PYTHONPATH"] = str(Path(__file__).resolve().parent.parent / "src")
    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import sys; from ethio_cal.cli import main; "
                f"rc = main(['--bar', '--db', {str(db)!r}]); "
                "assert rc == 0; "
                "assert 'textual' not in sys.modules, 'textual was imported during --bar!'"
            ),
        ],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
    assert len(lines) == 1
    data = json.loads(lines[0])
    assert "text" in data and "tooltip" in data


def test_notify_collect_and_dry_run(tmp_path: Path, capsys) -> None:
    db = tmp_path / "events.db"
    store = EventStore(db_path=db)
    store.add_event(
        EthDate(2019, 4, 20),
        title="Dentist",
        notes="Bole clinic",
        reminder_enabled=True,
        reminder_time="11:30",
    )
    # 12 days ahead from 2026-12-28 includes Genna (2027-01-07) + Dentist (2026-12-29)
    alerts = collect_notifications(
        days_ahead=12,
        db_path=db,
        reference_date=date(2026, 12, 28),
    )
    titles = [t for t, _ in alerts]
    assert any("Genna" in t for t in titles)
    assert any("Dentist" in t for t in titles)

    rc = main(["--notify", "--dry-run", "--days-ahead", "12", "--db", str(db)])
    assert rc == 0
    out = capsys.readouterr().out
    assert "Dentist" in out
