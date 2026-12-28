"""Unit tests for the kenat calendar engine and SQLite persistence."""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

import pytest

from ethio_cal.calendar_engine import (
    EthDate,
    ethiopian_to_gregorian,
    format_date_banner,
    format_geez,
    get_bahire_hasab_summary,
    get_day_details,
    get_days_in_month,
    get_holidays_for_month,
    get_month_view,
    get_time_display,
    get_upcoming_holidays,
    gregorian_to_ethiopian,
    is_ethiopian_leap_year,
    shift_date,
    shift_month,
    validate_ethiopian_date,
)
from ethio_cal.db import EventStore


class TestLeapYearAndPagume:
    @pytest.mark.parametrize(
        ("year", "is_leap", "pagume_days"),
        [
            (2015, True, 6),
            (2016, False, 5),
            (2017, False, 5),
            (2018, False, 5),
            (2019, True, 6),
        ],
    )
    def test_pagume_length_matches_leap_year(self, year: int, is_leap: bool, pagume_days: int) -> None:
        assert is_ethiopian_leap_year(year) is is_leap
        assert get_days_in_month(year, 13) == pagume_days
        view = get_month_view(year, 13)
        assert view.days_in_month == pagume_days
        assert view.is_leap_year is is_leap

    def test_validate_rejects_pagume_6_in_non_leap_year(self) -> None:
        with pytest.raises(ValueError):
            validate_ethiopian_date(2018, 13, 6)
        valid = validate_ethiopian_date(2019, 13, 6)
        assert valid == EthDate(2019, 13, 6)


class TestConversionsAndFormatting:
    @pytest.mark.parametrize(
        ("eth", "greg"),
        [
            (EthDate(2019, 1, 1), date(2026, 9, 11)),  # Enkutatash 2019 E.C.
            (EthDate(2019, 4, 19), date(2026, 12, 28)),  # Current date
            (EthDate(2019, 4, 29), date(2027, 1, 7)),  # Genna 2019 E.C.
            (EthDate(2019, 13, 6), date(2027, 9, 11)),  # Leap Pagume 6
            (EthDate(2018, 13, 5), date(2026, 9, 10)),  # Non-leap Pagume 5
        ],
    )
    def test_round_trip_conversion(self, eth: EthDate, greg: date) -> None:
        assert ethiopian_to_gregorian(eth.year, eth.month, eth.day) == greg
        assert gregorian_to_ethiopian(greg) == eth

    def test_geez_numerals_and_names(self) -> None:
        assert format_geez(1) == "፩"
        assert format_geez(19) == "፲፱"
        assert format_geez(2019) == "፳፻፲፱"
        d = EthDate(2019, 4, 19)
        assert d.month_name_en == "Tahsas"
        assert d.short_am_geez() == "ታህሳስ ፲፱"
        am_line, en_line, greg_line = format_date_banner(d)
        assert "፲፱" in am_line
        assert "Tahsas 19 2019" in en_line
        assert "December 28, 2026" in greg_line

    def test_month_and_date_shifting_across_pagume(self) -> None:
        assert shift_month(2018, 13, 1) == (2019, 1)
        assert shift_month(2019, 1, -1) == (2018, 13)
        assert shift_date(EthDate(2018, 13, 5), 1) == EthDate(2019, 1, 1)
        assert shift_date(EthDate(2019, 13, 6), 1) == EthDate(2020, 1, 1)

    def test_ethiopian_12_hour_time(self) -> None:
        morning = get_time_display(datetime(2026, 12, 28, 6, 0))
        assert morning.eth_hour == 12 and morning.eth_period == "day"
        afternoon = get_time_display(datetime(2026, 12, 28, 14, 55))
        assert afternoon.eth_hour == 8 and afternoon.eth_minute == 55 and afternoon.eth_period == "day"
        assert afternoon.local_text_24h == "14:55"
        evening = get_time_display(datetime(2026, 12, 28, 21, 15))
        assert evening.eth_hour == 3 and evening.eth_period == "night"


class TestHolidaysFastingAndBahireHasab:
    def test_major_holidays_detected(self) -> None:
        meskerem = get_holidays_for_month(2019, 1)
        keys = {h.key for h in meskerem}
        assert "enkutatash" in keys
        assert "meskel" in keys

        tahsas = get_holidays_for_month(2019, 4)
        assert any(h.key == "gena" and h.eth_date.day == 29 for h in tahsas)

    def test_fasting_periods_and_dihnet(self) -> None:
        # Tahsas 19, 2019 is during Tsome Nebiyat (Monday -> no Dihnet)
        _, fasts_mon = get_day_details(EthDate(2019, 4, 19))
        keys_mon = {f.key for f in fasts_mon}
        assert "TSOME_NEBIYAT" in keys_mon
        # Tahsas 21, 2019 is Wednesday -> Tsome Dihnet also applies
        _, fasts_wed = get_day_details(EthDate(2019, 4, 21))
        keys_wed = {f.key for f in fasts_wed}
        assert "TSOME_NEBIYAT" in keys_wed
        assert "TSOME_DIHENET" in keys_wed

    def test_bahire_hasab_summary(self) -> None:
        bh = get_bahire_hasab_summary(2019)
        assert bh.year == 2019
        assert bh.amete_alem == 7519
        assert bh.evangelist_en == "Luke"
        assert bh.fasika is not None

    def test_upcoming_holidays_includes_genna(self) -> None:
        upcoming = get_upcoming_holidays(days_ahead=14, today=EthDate(2019, 4, 19))
        assert any(h.key == "gena" and days == 10 for days, h in upcoming)


class TestEventStoreCRUD:
    def test_crud_and_upcoming_reminders(self, tmp_path: Path) -> None:
        db_file = tmp_path / "events.db"
        store = EventStore(db_path=db_file)
        target = EthDate(2019, 4, 19)

        ev = store.add_event(
            target,
            title="Coffee with Abebe",
            notes="Bole meetup",
            reminder_enabled=True,
            reminder_time="09:30",
        )
        assert ev.id > 0
        assert ev.greg_date == "2026-12-28"
        assert store.get_event_dates_in_month(2019, 4) == {19}

        listed = store.get_events_for_date(target)
        assert len(listed) == 1
        assert listed[0].title == "Coffee with Abebe"

        upcoming = store.get_upcoming_reminders(days_ahead=3, reference_date=date(2026, 12, 28))
        assert [u.id for u in upcoming] == [ev.id]

        # Event without reminder is excluded from upcoming reminders
        ev2 = store.add_event(target, title="Plain note", reminder_enabled=False)
        upcoming2 = store.get_upcoming_reminders(days_ahead=3, reference_date=date(2026, 12, 28))
        assert [u.id for u in upcoming2] == [ev.id]

        updated = store.update_event(ev.id, title="Updated Coffee", notes="Piassa")
        assert updated is not None
        assert updated.title == "Updated Coffee"
        assert updated.notes == "Piassa"

        assert store.delete_event(ev2.id) is True
        assert store.delete_event(99999) is False
        assert len(store.get_events_for_date(target)) == 1

    def test_rejects_empty_title(self, tmp_path: Path) -> None:
        store = EventStore(db_path=tmp_path / "events.db")
        with pytest.raises(ValueError):
            store.add_event(EthDate(2019, 4, 19), title="   ")
