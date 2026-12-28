"""Modal dialogs for ethio-cal: Add Event, Delete Confirm, Go to / Convert Date."""

from __future__ import annotations

import re
from datetime import date

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, Input, Label, Static

from ethio_cal.calendar_engine import (
    EthDate,
    gregorian_to_ethiopian,
    validate_ethiopian_date,
)
from ethio_cal.db import EventRecord


def _parse_ymd(raw: str) -> tuple[int, int, int]:
    """Parse ``YYYY-MM-DD`` or ``YYYY/MM/DD`` into integer ``(year, month, day)``."""
    parts = re.split(r"[-/\s]+", raw.strip())
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        raise ValueError("Enter date as YYYY-MM-DD or YYYY/MM/DD.")
    return int(parts[0]), int(parts[1]), int(parts[2])


class AddEventModal(ModalScreen[dict | None]):
    """Modal for creating a new event on the currently selected Ethiopian date."""

    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, target_date: EthDate) -> None:
        super().__init__()
        self.target_date = target_date

    def compose(self) -> ComposeResult:
        greg = self.target_date.to_gregorian()
        with Vertical(classes="modal-dialog"):
            yield Label("Add Event", classes="modal-title")
            yield Label(
                f"{self.target_date.month_name_en} {self.target_date.day}, {self.target_date.year} E.C. "
                f"({self.target_date.full_am_geez()}) · {greg.isoformat()}",
                classes="modal-subtitle",
            )
            yield Label("Title", classes="field-label")
            yield Input(placeholder="Event title", id="event-title")
            yield Label("Notes (optional)", classes="field-label")
            yield Input(placeholder="Details or location", id="event-notes")
            yield Checkbox("Enable reminder notification", value=False, id="event-reminder")
            yield Label("Reminder time (HH:MM, optional)", classes="field-label")
            yield Input(placeholder="09:00", id="event-time")
            yield Static("", id="add-error", classes="modal-error")
            with Horizontal(classes="modal-buttons"):
                yield Button("Cancel", id="btn-cancel")
                yield Button("Save", variant="primary", id="btn-save")

    def on_mount(self) -> None:
        self.query_one("#event-title", Input).focus()

    def action_cancel(self) -> None:
        self.dismiss(None)

    def _submit(self) -> None:
        title = self.query_one("#event-title", Input).value.strip()
        notes = self.query_one("#event-notes", Input).value.strip()
        reminder = self.query_one("#event-reminder", Checkbox).value
        rem_time = self.query_one("#event-time", Input).value.strip()
        error = self.query_one("#add-error", Static)

        if not title:
            error.update("Title is required.")
            return
        if rem_time and not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", rem_time):
            error.update("Reminder time must be HH:MM (24-hour).")
            return

        self.dismiss(
            {
                "title": title,
                "notes": notes,
                "reminder_enabled": reminder,
                "reminder_time": rem_time or None,
            }
        )

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-save":
            self._submit()
        else:
            self.dismiss(None)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        self._submit()


class ConfirmDeleteModal(ModalScreen[bool]):
    """Safety confirmation dialog before deleting an event."""

    BINDINGS = [
        Binding("escape", "cancel", "Cancel"),
        Binding("n", "cancel", "No"),
        Binding("y", "confirm", "Yes"),
    ]

    def __init__(self, record: EventRecord) -> None:
        super().__init__()
        self.record = record

    def compose(self) -> ComposeResult:
        with Vertical(classes="modal-dialog"):
            yield Label("Delete Event?", classes="modal-title")
            yield Label(
                f"Remove \"{self.record.title}\" on "
                f"{self.record.eth_date.month_name_en} {self.record.eth_day}, {self.record.eth_year} E.C.?",
                classes="modal-subtitle",
            )
            with Horizontal(classes="modal-buttons"):
                yield Button("Cancel (n)", id="btn-cancel")
                yield Button("Delete (y)", variant="error", id="btn-delete")

    def on_mount(self) -> None:
        self.query_one("#btn-delete", Button).focus()

    def action_cancel(self) -> None:
        self.dismiss(False)

    def action_confirm(self) -> None:
        self.dismiss(True)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "btn-delete")


class GoToDateModal(ModalScreen[EthDate | None]):
    """Jump to an Ethiopian or Gregorian date with live bidirectional conversion."""

    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, current_date: EthDate) -> None:
        super().__init__()
        self.current_date = current_date
        self.mode = "ethiopian"  # "ethiopian" | "gregorian"

    def compose(self) -> ComposeResult:
        with Vertical(classes="modal-dialog"):
            yield Label("Go to Date / Convert Date", classes="modal-title")
            with Horizontal(id="mode-row"):
                yield Button("Ethiopian (E.C.)", variant="primary", id="mode-eth")
                yield Button("Gregorian (G.C.)", id="mode-greg")
            yield Label("Enter date (YYYY-MM-DD or YYYY/MM/DD)", id="goto-label", classes="field-label")
            yield Input(
                value=f"{self.current_date.year}-{self.current_date.month:02d}-{self.current_date.day:02d}",
                id="goto-input",
            )
            yield Static("", id="goto-preview", classes="modal-preview")
            yield Static("", id="goto-error", classes="modal-error")
            with Horizontal(classes="modal-buttons"):
                yield Button("Cancel", id="btn-cancel")
                yield Button("Jump", variant="primary", id="btn-jump")

    def on_mount(self) -> None:
        self._update_preview()
        self.query_one("#goto-input", Input).focus()

    def action_cancel(self) -> None:
        self.dismiss(None)

    def _parse_target(self) -> EthDate:
        raw = self.query_one("#goto-input", Input).value
        year, month, day = _parse_ymd(raw)
        if self.mode == "ethiopian":
            return validate_ethiopian_date(year, month, day)
        greg = date(year, month, day)
        return gregorian_to_ethiopian(greg)

    def _update_preview(self) -> None:
        preview = self.query_one("#goto-preview", Static)
        error = self.query_one("#goto-error", Static)
        try:
            eth = self._parse_target()
        except ValueError as exc:
            preview.update("")
            error.update(str(exc))
            return
        greg = eth.to_gregorian()
        error.update("")
        preview.update(
            f"E.C.: {eth.month_name_en} {eth.day}, {eth.year} ({eth.full_am_geez()})\n"
            f"G.C.: {greg.strftime('%A, %B %d, %Y')}"
        )

    def _set_mode(self, mode: str) -> None:
        self.mode = mode
        eth_btn = self.query_one("#mode-eth", Button)
        greg_btn = self.query_one("#mode-greg", Button)
        inp = self.query_one("#goto-input", Input)
        if mode == "ethiopian":
            eth_btn.variant = "primary"
            greg_btn.variant = "default"
            inp.value = f"{self.current_date.year}-{self.current_date.month:02d}-{self.current_date.day:02d}"
        else:
            eth_btn.variant = "default"
            greg_btn.variant = "primary"
            inp.value = self.current_date.to_gregorian().isoformat()
        self._update_preview()
        inp.focus()

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "goto-input":
            self._update_preview()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id
        if btn_id == "mode-eth":
            self._set_mode("ethiopian")
        elif btn_id == "mode-greg":
            self._set_mode("gregorian")
        elif btn_id == "btn-jump":
            self._submit()
        else:
            self.dismiss(None)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "goto-input":
            self._submit()

    def _submit(self) -> None:
        try:
            eth = self._parse_target()
        except ValueError as exc:
            self.query_one("#goto-error", Static).update(str(exc))
            return
        self.dismiss(eth)
