"""Textual TUI for ethio-cal with terminal ANSI theming and Vim navigation."""

from __future__ import annotations

from pathlib import Path

from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Static

from ethio_cal.calendar_engine import (
    WEEKDAY_HEADERS_EN,
    CalendarDay,
    EthDate,
    MonthView,
    format_date_banner,
    get_day_details,
    get_days_in_month,
    get_month_view,
    get_time_display,
    shift_date,
    shift_month,
    today_ethiopian,
)
from ethio_cal.db import EventRecord, EventStore
from ethio_cal.modals import AddEventModal, ConfirmDeleteModal, GoToDateModal


class EthioCalApp(App[None]):
    """Keyboard-first Ethiopian Calendar TUI inheriting Omarchy ANSI colors."""

    TITLE = "ethio-cal"
    CSS_PATH = "styles.tcss"

    BINDINGS = [
        Binding("h", "move_day(-1)", "Prev day", show=False),
        Binding("left", "move_day(-1)", "Prev day", show=False),
        Binding("l", "move_day(1)", "Next day", show=False),
        Binding("right", "move_day(1)", "Next day", show=False),
        Binding("k", "move_day(-7)", "Prev week", show=False),
        Binding("up", "move_day(-7)", "Prev week", show=False),
        Binding("j", "move_day(7)", "Next week", show=False),
        Binding("down", "move_day(7)", "Next week", show=False),
        Binding("[", "change_month(-1)", "Prev month", show=False),
        Binding("]", "change_month(1)", "Next month", show=False),
        Binding("t", "jump_today", "Today", show=False),
        Binding("a", "add_event", "Add event", show=False),
        Binding("d", "delete_event", "Delete event", show=False),
        Binding("n", "next_event", "Next event", show=False),
        Binding("g", "goto_date", "Go to / convert date", show=False),
        Binding("q", "quit", "Quit", show=False),
    ]

    def __init__(
        self,
        db_path: str | Path | None = None,
        initial_date: EthDate | None = None,
    ) -> None:
        super().__init__()
        self.theme = "ansi-dark"
        self.store = EventStore(db_path=db_path)
        self.today: EthDate = today_ethiopian()
        self.selected_date: EthDate = initial_date or self.today
        self.selected_event_idx: int = 0
        self._current_events: list[EventRecord] = []
        self._month_view: MonthView | None = None

    def compose(self) -> ComposeResult:
        with Horizontal(id="header-bar"):
            yield Static("", id="header-dates")
            yield Static("", id="header-clock")
        with Horizontal(id="main-area"):
            with Vertical(id="calendar-pane"):
                yield Static("", id="month-bar")
                yield Static("", id="calendar-grid")
                yield Static(
                    "[cyan]◆[/cyan] Today  [yellow]★[/yellow] Holiday  "
                    "[green]◌[/green] Fast  [blue]●[/blue] Event",
                    id="grid-legend",
                )
            with VerticalScroll(id="side-panel"):
                yield Static("", id="side-selected-date")
                yield Static("", id="side-holidays")
                yield Static("", id="side-fastings")
                yield Static("", id="side-events")
                yield Static("", id="side-bahire-hasab")
        yield Static(
            "h/j/k/l:Move  \\[/]:Month  t:Today  a:Add  d:Delete  g:Go/Convert  q:Quit",
            id="footer-bar",
        )

    def on_mount(self) -> None:
        self._refresh_header()
        self._refresh_all()
        self.set_interval(15.0, self._refresh_header)

    def _refresh_header(self) -> None:
        am_line, en_line, greg_line = format_date_banner(self.today)
        header_dates = Text()
        header_dates.append(am_line, style="bold cyan")
        header_dates.append("\n")
        header_dates.append(f"{en_line}  ·  {greg_line}", style="dim")
        self.query_one("#header-dates", Static).update(header_dates)

        now = get_time_display()
        header_clock = Text()
        header_clock.append(now.eth_text_am_geez, style="bold")
        header_clock.append("\n")
        header_clock.append(f"{now.eth_text_en}  ·  {now.local_text_24h}", style="dim")
        self.query_one("#header-clock", Static).update(header_clock)

    def _refresh_all(self) -> None:
        event_days = self.store.get_event_dates_in_month(
            self.selected_date.year, self.selected_date.month
        )
        self._month_view = get_month_view(
            self.selected_date.year,
            self.selected_date.month,
            event_days=event_days,
            today=self.today,
        )
        self._render_month_bar(self._month_view)
        self._render_calendar_grid(self._month_view)
        self._render_side_panel(self._month_view)

    def _render_month_bar(self, mv: MonthView) -> None:
        bar = Text()
        bar.append("‹ ", style="dim")
        bar.append(f"{mv.month_name_en} {mv.year} E.C.", style="bold")
        bar.append(f" · {mv.month_name_am}", style="bold cyan")
        if mv.month == 13:
            tag = "Leap · 6d" if mv.is_leap_year else "5d"
            bar.append(f" ({tag})", style="yellow")
        bar.append(" ›", style="dim")
        bar.append(f"   {mv.gregorian_span}", style="dim")
        self.query_one("#month-bar", Static).update(bar)

    def _cell_style_and_markers(self, day: CalendarDay) -> tuple[str, str]:
        is_selected = day.eth == self.selected_date
        if is_selected:
            style = "bold reverse cyan" if day.is_today else "bold reverse"
        elif day.is_today:
            style = "bold cyan"
        elif day.holidays:
            style = "bold yellow"
        elif day.is_weekend:
            style = "dim"
        else:
            style = ""

        markers = ""
        if day.is_today:
            markers += "◆"
        if day.holidays:
            markers += "★"
        if day.fastings:
            markers += "◌"
        if day.has_events:
            markers += "●"
        return style, markers

    def _render_calendar_grid(self, mv: MonthView) -> None:
        # Fixed-width ASCII column layout stays aligned at 80x24 and 96x32.
        col_w = 6
        grid = Text()
        for idx, hdr in enumerate(WEEKDAY_HEADERS_EN):
            hdr_style = "dim" if idx >= 5 else "bold"
            grid.append(f"{hdr:^{col_w}}", style=hdr_style)
            if idx < 6:
                grid.append(" ")
        grid.append("\n")
        grid.append("─" * (col_w * 7 + 6), style="dim")
        grid.append("\n")

        for week in mv.weeks:
            # Row 1: Primary Ethiopian day number + markers
            for idx, cell in enumerate(week):
                if cell is None:
                    grid.append(" " * col_w)
                else:
                    style, markers = self._cell_style_and_markers(cell)
                    label = f"{cell.eth.day:>2}{markers:<3}"
                    grid.append(f"{label:<{col_w}}", style=style)
                if idx < 6:
                    grid.append(" ")
            grid.append("\n")

            # Row 2: Secondary Gregorian day number
            for idx, cell in enumerate(week):
                if cell is None:
                    grid.append(" " * col_w)
                else:
                    g_label = (
                        f"{cell.greg.strftime('%b')}{cell.greg.day}"
                        if cell.greg.day == 1
                        else f"{cell.greg.day:>2}"
                    )
                    is_selected = cell.eth == self.selected_date
                    g_style = "reverse dim" if is_selected else "dim"
                    grid.append(f"{g_label:<{col_w}}", style=g_style)
                if idx < 6:
                    grid.append(" ")
            grid.append("\n")

        self.query_one("#calendar-grid", Static).update(grid)

    def _render_side_panel(self, mv: MonthView) -> None:
        eth = self.selected_date
        greg = eth.to_gregorian()
        holidays, fastings = get_day_details(eth)
        self._current_events = self.store.get_events_for_date(eth)
        if self._current_events:
            self.selected_event_idx %= len(self._current_events)
        else:
            self.selected_event_idx = 0

        # Selected date header
        sel = Text()
        sel.append(f"{eth.month_name_en} {eth.day}, {eth.year} E.C.\n", style="bold cyan")
        sel.append(f"{eth.full_am_geez()}\n", style="bold")
        sel.append(greg.strftime("%A, %B %d, %Y"), style="dim")
        if eth == self.today:
            sel.append("  [Today]", style="bold cyan")
        self.query_one("#side-selected-date", Static).update(sel)

        # Holidays
        hol_t = Text()
        hol_t.append("Holidays\n", style="bold yellow")
        if holidays:
            for h in holidays:
                tag = " (Public)" if h.is_public else ""
                hol_t.append(f"★ {h.name_en}{tag}\n", style="bold")
                hol_t.append(f"  {h.name_am}\n", style="yellow")
                if h.description_en:
                    hol_t.append(f"  {h.description_en}\n", style="dim")
        else:
            hol_t.append("  None\n", style="dim")
        self.query_one("#side-holidays", Static).update(hol_t)

        # Fasting periods (Tsome)
        fast_t = Text()
        fast_t.append("Fasting (Tsome)\n", style="bold green")
        if fastings:
            for f in fastings:
                fast_t.append(f"◌ {f.name_en}\n", style="green")
                fast_t.append(f"  {f.name_am}\n", style="dim")
        else:
            fast_t.append("  None\n", style="dim")
        self.query_one("#side-fastings", Static).update(fast_t)

        # Saved user events
        ev_t = Text()
        ev_t.append(f"Events ({len(self._current_events)})\n", style="bold blue")
        if self._current_events:
            for i, ev in enumerate(self._current_events):
                prefix = "▸ " if i == self.selected_event_idx else "  "
                row_style = "bold" if i == self.selected_event_idx else ""
                rem = f" [{ev.reminder_time or 'rem'}]" if ev.reminder_enabled else ""
                ev_t.append(f"{prefix}{ev.title}{rem}\n", style=row_style)
                if ev.notes:
                    ev_t.append(f"    {ev.notes}\n", style="dim")
        else:
            ev_t.append("  No events. Press 'a' to add.\n", style="dim")
        self.query_one("#side-events", Static).update(ev_t)

        # Bahire Hasab compact block
        bh = mv.bahire_hasab
        bh_t = Text()
        bh_t.append(f"Bahire Hasab ({bh.year} E.C.)\n", style="bold")
        bh_t.append(
            f"Evangelist: {bh.evangelist_en} ({bh.evangelist_am})\n"
            f"Amete Alem: {bh.amete_alem} · New Year: {bh.new_year_day_en}\n"
            f"Abektie: {bh.abektie} · Metqi: {bh.metqi} · Wenber: {bh.wenber}\n"
        )
        if bh.fasika:
            bh_t.append(f"Fasika: {bh.fasika.month_name_en} {bh.fasika.day}")
        self.query_one("#side-bahire-hasab", Static).update(bh_t)

    def action_move_day(self, delta: int) -> None:
        self.selected_date = shift_date(self.selected_date, delta)
        self.selected_event_idx = 0
        self._refresh_all()

    def action_change_month(self, delta: int) -> None:
        new_year, new_month = shift_month(
            self.selected_date.year, self.selected_date.month, delta
        )
        max_day = get_days_in_month(new_year, new_month)
        self.selected_date = EthDate(new_year, new_month, min(self.selected_date.day, max_day))
        self.selected_event_idx = 0
        self._refresh_all()

    def action_jump_today(self) -> None:
        self.today = today_ethiopian()
        self.selected_date = self.today
        self.selected_event_idx = 0
        self._refresh_header()
        self._refresh_all()

    def action_next_event(self) -> None:
        if len(self._current_events) > 1:
            self.selected_event_idx = (self.selected_event_idx + 1) % len(self._current_events)
            if self._month_view is not None:
                self._render_side_panel(self._month_view)

    def action_add_event(self) -> None:
        def _handle_result(payload: dict | None) -> None:
            if not payload:
                return
            self.store.add_event(
                self.selected_date,
                title=payload["title"],
                notes=payload["notes"],
                reminder_enabled=payload["reminder_enabled"],
                reminder_time=payload["reminder_time"],
            )
            self._refresh_all()

        self.push_screen(AddEventModal(self.selected_date), _handle_result)

    def action_delete_event(self) -> None:
        if not self._current_events:
            return
        record = self._current_events[self.selected_event_idx]

        def _handle_confirm(confirmed: bool | None) -> None:
            if confirmed:
                self.store.delete_event(record.id)
                self.selected_event_idx = max(0, self.selected_event_idx - 1)
                self._refresh_all()

        self.push_screen(ConfirmDeleteModal(record), _handle_confirm)

    def action_goto_date(self) -> None:
        def _handle_jump(target: EthDate | None) -> None:
            if target is not None:
                self.selected_date = target
                self.selected_event_idx = 0
                self._refresh_all()

        self.push_screen(GoToDateModal(self.selected_date), _handle_jump)


def run_tui(db_path: str | Path | None = None) -> None:
    """Entrypoint helper for launching the Textual TUI."""
    EthioCalApp(db_path=db_path).run()
