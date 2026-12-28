"""Headless Textual pilot tests for TUI layout, ANSI theming, and keybindings."""

from __future__ import annotations

import asyncio
import re
from pathlib import Path

from textual.widgets import Static

from ethio_cal.app import EthioCalApp
from ethio_cal.calendar_engine import EthDate
from ethio_cal.modals import AddEventModal, ConfirmDeleteModal, GoToDateModal


def test_no_hardcoded_hex_colors_in_ui() -> None:
    pkg_dir = Path(__file__).resolve().parent.parent / "src" / "ethio_cal"
    hex_pattern = re.compile(r"#[0-9a-fA-F]{3,8}(?![a-zA-Z0-9_-])")
    for fname in ("styles.tcss", "app.py", "modals.py"):
        content = (pkg_dir / fname).read_text(encoding="utf-8")
        # Ignore CSS id selectors like #header-bar (only match hex colors)
        matches = [m.group(0) for m in hex_pattern.finditer(content)]
        assert matches == [], f"Found hardcoded hex color(s) in {fname}: {matches}"


def test_tui_navigation_and_layout(tmp_path: Path) -> None:
    async def scenario() -> None:
        app = EthioCalApp(db_path=tmp_path / "events.db", initial_date=EthDate(2019, 4, 19))
        async with app.run_test(size=(96, 32)) as pilot:
            await pilot.pause()
            assert app.theme == "ansi-dark"
            assert app.query_one("#header-dates", Static)
            assert app.query_one("#calendar-grid", Static)
            assert app.query_one("#side-panel")

            # Vim navigation h/j/k/l
            await pilot.press("l")
            assert app.selected_date == EthDate(2019, 4, 20)
            await pilot.press("h")
            assert app.selected_date == EthDate(2019, 4, 19)
            await pilot.press("j")
            assert app.selected_date == EthDate(2019, 4, 26)
            await pilot.press("k")
            assert app.selected_date == EthDate(2019, 4, 19)

            # Arrow navigation
            await pilot.press("right")
            assert app.selected_date == EthDate(2019, 4, 20)
            await pilot.press("left")
            assert app.selected_date == EthDate(2019, 4, 19)

            # Month switching [ and ]
            await pilot.press("]")
            assert (app.selected_date.year, app.selected_date.month) == (2019, 5)
            await pilot.press("[")
            assert (app.selected_date.year, app.selected_date.month) == (2019, 4)

            # Jump to today
            await pilot.press("t")
            assert app.selected_date == app.today

    asyncio.run(scenario())


def test_tui_add_and_delete_event_modals(tmp_path: Path) -> None:
    async def scenario() -> None:
        db = tmp_path / "events.db"
        start = EthDate(2019, 4, 19)
        app = EthioCalApp(db_path=db, initial_date=start)
        async with app.run_test(size=(96, 32)) as pilot:
            await pilot.pause()

            # Open Add Event modal
            await pilot.press("a")
            await pilot.pause()
            assert isinstance(app.screen, AddEventModal)
            await pilot.click("#event-title")
            await pilot.press(*list("Buna Meeting"))
            await pilot.click("#btn-save")
            await pilot.pause()

            events = app.store.get_events_for_date(start)
            assert len(events) == 1
            assert events[0].title == "Buna Meeting"
            side_events = str(app.query_one("#side-events", Static).render())
            assert "Buna Meeting" in side_events

            # Open Delete Confirm modal and confirm with 'y'
            await pilot.press("d")
            await pilot.pause()
            assert isinstance(app.screen, ConfirmDeleteModal)
            await pilot.press("y")
            await pilot.pause()

            assert app.store.get_events_for_date(start) == []

    asyncio.run(scenario())


def test_tui_goto_convert_modal(tmp_path: Path) -> None:
    async def scenario() -> None:
        app = EthioCalApp(db_path=tmp_path / "events.db", initial_date=EthDate(2019, 4, 19))
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.pause()

            # Open Go to Date / Convert modal
            await pilot.press("g")
            await pilot.pause()
            assert isinstance(app.screen, GoToDateModal)

            # Switch to Gregorian mode and jump to 2027-01-07 (Genna: 2019/4/29)
            await pilot.click("#mode-greg")
            await pilot.pause()
            inp = app.screen.query_one("#goto-input")
            inp.value = "2027-01-07"
            await pilot.pause()
            preview = str(app.screen.query_one("#goto-preview", Static).render())
            assert "Tahsas 29, 2019" in preview

            await pilot.click("#btn-jump")
            await pilot.pause()
            assert app.selected_date == EthDate(2019, 4, 29)
            holidays_text = str(app.query_one("#side-holidays", Static).render())
            assert "Genna" in holidays_text

    asyncio.run(scenario())
