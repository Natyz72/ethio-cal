"""Lightweight SQLite persistence for ethio-cal user events and reminders."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Iterator

from ethio_cal.calendar_engine import EthDate, ethiopian_to_gregorian


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    eth_year INTEGER NOT NULL,
    eth_month INTEGER NOT NULL CHECK (eth_month BETWEEN 1 AND 13),
    eth_day INTEGER NOT NULL CHECK (eth_day BETWEEN 1 AND 30),
    greg_date TEXT NOT NULL,
    title TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    reminder_enabled INTEGER NOT NULL DEFAULT 0 CHECK (reminder_enabled IN (0, 1)),
    reminder_time TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_events_eth_ym
    ON events (eth_year, eth_month, eth_day);

CREATE INDEX IF NOT EXISTS idx_events_greg_date
    ON events (greg_date);
"""


def default_db_path() -> Path:
    """Resolve ``~/.local/share/ethio-cal/events.db`` (honoring ``XDG_DATA_HOME``)."""
    xdg = os.environ.get("XDG_DATA_HOME")
    base = Path(xdg) if xdg else Path.home() / ".local" / "share"
    return base / "ethio-cal" / "events.db"


@dataclass(frozen=True)
class EventRecord:
    """A saved user event stored in SQLite."""

    id: int
    eth_year: int
    eth_month: int
    eth_day: int
    greg_date: str
    title: str
    notes: str
    reminder_enabled: bool
    reminder_time: str | None
    created_at: str
    updated_at: str

    @property
    def eth_date(self) -> EthDate:
        return EthDate(self.eth_year, self.eth_month, self.eth_day)


class EventStore:
    """SQLite repository for user calendar events and reminders."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        env_override = os.environ.get("ETHIO_CAL_DB")
        if db_path is not None:
            self.db_path = Path(db_path)
        elif env_override:
            self.db_path = Path(env_override)
        else:
            self.db_path = default_db_path()
        self.init_db()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA_SQL)

    @staticmethod
    def _row_to_event(row: sqlite3.Row) -> EventRecord:
        return EventRecord(
            id=int(row["id"]),
            eth_year=int(row["eth_year"]),
            eth_month=int(row["eth_month"]),
            eth_day=int(row["eth_day"]),
            greg_date=str(row["greg_date"]),
            title=str(row["title"]),
            notes=str(row["notes"]),
            reminder_enabled=bool(row["reminder_enabled"]),
            reminder_time=row["reminder_time"],
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
        )

    def add_event(
        self,
        eth_date: EthDate,
        title: str,
        notes: str = "",
        reminder_enabled: bool = False,
        reminder_time: str | None = None,
    ) -> EventRecord:
        clean_title = title.strip()
        if not clean_title:
            raise ValueError("Event title cannot be empty.")
        clean_notes = notes.strip()
        clean_time = reminder_time.strip() if reminder_time and reminder_time.strip() else None
        greg_iso = ethiopian_to_gregorian(eth_date.year, eth_date.month, eth_date.day).isoformat()
        now_iso = datetime.now().isoformat(timespec="seconds")

        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO events (
                    eth_year, eth_month, eth_day, greg_date,
                    title, notes, reminder_enabled, reminder_time,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    eth_date.year,
                    eth_date.month,
                    eth_date.day,
                    greg_iso,
                    clean_title,
                    clean_notes,
                    1 if reminder_enabled else 0,
                    clean_time,
                    now_iso,
                    now_iso,
                ),
            )
            row = conn.execute("SELECT * FROM events WHERE id = ?", (cur.lastrowid,)).fetchone()
        assert row is not None
        return self._row_to_event(row)

    def get_events_for_date(self, eth_date: EthDate) -> list[EventRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM events
                WHERE eth_year = ? AND eth_month = ? AND eth_day = ?
                ORDER BY COALESCE(reminder_time, '99:99'), id
                """,
                (eth_date.year, eth_date.month, eth_date.day),
            ).fetchall()
        return [self._row_to_event(r) for r in rows]

    def get_event_dates_in_month(self, eth_year: int, eth_month: int) -> set[int]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT DISTINCT eth_day FROM events
                WHERE eth_year = ? AND eth_month = ?
                """,
                (eth_year, eth_month),
            ).fetchall()
        return {int(r["eth_day"]) for r in rows}

    def get_upcoming_reminders(
        self,
        days_ahead: int = 3,
        reference_date: date | None = None,
    ) -> list[EventRecord]:
        start = reference_date or date.today()
        end = start + timedelta(days=days_ahead)
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM events
                WHERE reminder_enabled = 1
                  AND greg_date BETWEEN ? AND ?
                ORDER BY greg_date, COALESCE(reminder_time, '99:99'), id
                """,
                (start.isoformat(), end.isoformat()),
            ).fetchall()
        return [self._row_to_event(r) for r in rows]

    def update_event(
        self,
        event_id: int,
        title: str | None = None,
        notes: str | None = None,
        reminder_enabled: bool | None = None,
        reminder_time: str | None = None,
    ) -> EventRecord | None:
        with self._connect() as conn:
            existing = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
            if existing is None:
                return None
            new_title = title.strip() if title is not None else str(existing["title"])
            if not new_title:
                raise ValueError("Event title cannot be empty.")
            new_notes = notes.strip() if notes is not None else str(existing["notes"])
            new_rem = (
                (1 if reminder_enabled else 0)
                if reminder_enabled is not None
                else int(existing["reminder_enabled"])
            )
            new_time = (
                (reminder_time.strip() or None)
                if reminder_time is not None
                else existing["reminder_time"]
            )
            now_iso = datetime.now().isoformat(timespec="seconds")
            conn.execute(
                """
                UPDATE events
                SET title = ?, notes = ?, reminder_enabled = ?, reminder_time = ?, updated_at = ?
                WHERE id = ?
                """,
                (new_title, new_notes, new_rem, new_time, now_iso, event_id),
            )
            updated = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
        assert updated is not None
        return self._row_to_event(updated)

    def delete_event(self, event_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM events WHERE id = ?", (event_id,))
            return cur.rowcount > 0
