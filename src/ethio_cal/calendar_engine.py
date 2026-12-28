"""Core Ethiopian calendar adapter backed exclusively by ``kenat``.

Zero manual Ethiopian<->Gregorian math, leap-year formulas, Ge'ez tables, or
Bahire Hasab calculations live here; every computation delegates to ``kenat``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from functools import lru_cache
from typing import Iterable

from kenat import (
    FastingKeys,
    MONTH_NAMES,
    Kenat,
    MonthGrid,
    Time,
    get_bahire_hasab,
    get_fasting_days,
    get_fasting_info,
    get_holidays_for_year,
    get_holidays_in_month,
    is_tsome_dihnet_fast_day,
    to_ec,
    to_gc,
    to_geez,
)

# Monday-first grid headers matching MonthGrid(..., weekStart=1)
WEEKDAY_HEADERS_EN: tuple[str, ...] = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
WEEKDAY_HEADERS_AM: tuple[str, ...] = ("ሰኞ", "ማክ", "ረቡ", "ሐሙ", "ዓር", "ቅዳ", "እሑ")

# Fasting keys queried from kenat (excluding TSOME_DIHENET handled per day)
PERIOD_FASTING_KEYS: tuple[str, ...] = (
    FastingKeys.TSOME_NEBIYAT,
    FastingKeys.NINEVEH,
    FastingKeys.ABIY_TSOME,
    FastingKeys.TSOME_HIRKAL,
    FastingKeys.TSOME_ARBA,
    FastingKeys.HIMAMAT,
    FastingKeys.TSOME_HAWARYAT,
    FastingKeys.FILSETA,
    FastingKeys.TSOME_TSIGE,
    FastingKeys.GAHAD_GENNA,
    FastingKeys.GAHAD,
    FastingKeys.RAMADAN,
)


@dataclass(frozen=True)
class EthDate:
    """Ethiopian calendar date value."""

    year: int
    month: int
    day: int

    @property
    def month_name_en(self) -> str:
        return MONTH_NAMES["english"][self.month - 1]

    @property
    def month_name_am(self) -> str:
        return MONTH_NAMES["amharic"][self.month - 1]

    @property
    def day_geez(self) -> str:
        return to_geez(self.day)

    @property
    def year_geez(self) -> str:
        return to_geez(self.year)

    def short_am_geez(self) -> str:
        """Compact bar label, e.g. 'ታህሳስ ፲፱'."""
        return f"{self.month_name_am} {self.day_geez}"

    def full_am_geez(self) -> str:
        """Full Amharic date with Ge'ez numerals, e.g. 'ታህሳስ ፲፱ ፳፻፲፱'."""
        return f"{self.month_name_am} {self.day_geez} {self.year_geez}"

    def to_gregorian(self) -> date:
        gc = to_gc(self.year, self.month, self.day)
        return gc if isinstance(gc, date) else date(gc["year"], gc["month"], gc["day"])

    def to_kenat(self) -> Kenat:
        return Kenat(f"{self.year}/{self.month}/{self.day}")


@dataclass(frozen=True)
class HolidayInfo:
    """Merged Amharic + English holiday metadata returned by kenat."""

    key: str
    eth_date: EthDate
    name_am: str
    name_en: str
    description_en: str
    tags: tuple[str, ...]
    movable: bool

    @property
    def is_public(self) -> bool:
        return "public" in self.tags


@dataclass(frozen=True)
class FastingInfo:
    """Fasting period / day metadata returned by kenat."""

    key: str
    name_am: str
    name_en: str


@dataclass(frozen=True)
class BahireHasabSummary:
    """Selected annual Bahire Hasab metadata from kenat."""

    year: int
    amete_alem: int
    evangelist_en: str
    evangelist_am: str
    new_year_day_en: str
    new_year_day_am: str
    abektie: int
    metqi: int
    wenber: int
    medeb: int
    nineveh: EthDate
    fasika: EthDate | None


@dataclass(frozen=True)
class TimeDisplay:
    """Ethiopian 12-hour traditional time paired with local 24-hour time."""

    eth_hour: int
    eth_minute: int
    eth_period: str  # "day" | "night"
    eth_text_en: str
    eth_text_am_geez: str
    local_text_24h: str


@dataclass(frozen=True)
class CalendarDay:
    """One day cell in a 7-column Ethiopian monthly grid."""

    eth: EthDate
    greg: date
    weekday: int  # kenat weekday: 0=Sun, 1=Mon, ..., 6=Sat
    is_today: bool
    is_weekend: bool
    holidays: tuple[HolidayInfo, ...]
    fastings: tuple[FastingInfo, ...]
    has_events: bool = False


@dataclass(frozen=True)
class MonthView:
    """Full Monday-first 7-column grid for an Ethiopian month."""

    year: int
    month: int
    month_name_en: str
    month_name_am: str
    days_in_month: int
    is_leap_year: bool
    weeks: tuple[tuple[CalendarDay | None, ...], ...]
    gregorian_span: str
    bahire_hasab: BahireHasabSummary


def today_ethiopian() -> EthDate:
    """Return the current Ethiopian date via kenat."""
    raw = Kenat.now().get_ethiopian()
    return EthDate(raw["year"], raw["month"], raw["day"])


def gregorian_to_ethiopian(d: date) -> EthDate:
    """Convert a standard ``datetime.date`` to ``EthDate`` via kenat."""
    raw = to_ec(d.year, d.month, d.day)
    return EthDate(raw["year"], raw["month"], raw["day"])


def ethiopian_to_gregorian(year: int, month: int, day: int) -> date:
    """Convert an Ethiopian Y/M/D to ``datetime.date`` via kenat."""
    gc = to_gc(year, month, day)
    return gc if isinstance(gc, date) else date(gc["year"], gc["month"], gc["day"])


def format_geez(number: int) -> str:
    """Convert an integer to Ge'ez numerals via kenat."""
    return to_geez(number)


def is_ethiopian_leap_year(year: int) -> bool:
    """Return True if ``year`` (E.C.) is a leap year (6-day Pagume) via kenat."""
    return bool(Kenat(f"{year}/1/1").is_leap_year())


def get_days_in_month(year: int, month: int) -> int:
    """Return number of real days in an Ethiopian month (30, or 5/6 for Pagume)."""
    if not (1 <= month <= 13):
        raise ValueError(f"Ethiopian month must be between 1 and 13, got {month}")
    grid = MonthGrid({"year": year, "month": month, "weekStart": 1}).generate()
    return sum(1 for cell in grid["flat_days"] if cell is not None)


def validate_ethiopian_date(year: int, month: int, day: int) -> EthDate:
    """Validate an Ethiopian date against kenat's month lengths and return ``EthDate``."""
    max_day = get_days_in_month(year, month)
    if not (1 <= day <= max_day):
        raise ValueError(
            f"Invalid Ethiopian day {day} for {MONTH_NAMES['english'][month - 1]} {year} "
            f"(valid range: 1-{max_day})"
        )
    return EthDate(year, month, day)


def shift_month(year: int, month: int, delta: int) -> tuple[int, int]:
    """Advance or rewind ``(year, month)`` across the 13-month Ethiopian year."""
    total = (year * 13) + (month - 1) + delta
    new_year, zero_based_month = divmod(total, 13)
    return new_year, zero_based_month + 1


def shift_date(eth: EthDate, days: int) -> EthDate:
    """Move an Ethiopian date forward or backward by ``days`` via kenat."""
    shifted = eth.to_kenat().add_days(days).get_ethiopian()
    return EthDate(shifted["year"], shifted["month"], shifted["day"])


def get_time_display(now: datetime | None = None) -> TimeDisplay:
    """Format current local 24-hour time and traditional 12-hour Ethiopian time."""
    dt = now or datetime.now()
    eth_time = Time.from_gregorian(dt.hour, dt.minute)
    return TimeDisplay(
        eth_hour=eth_time.hour,
        eth_minute=eth_time.minute,
        eth_period=eth_time.period,
        eth_text_en=eth_time.format(lang="english", use_geez=False, show_period=True),
        eth_text_am_geez=eth_time.format(lang="amharic", use_geez=True, show_period=True),
        local_text_24h=dt.strftime("%H:%M"),
    )


def format_date_banner(eth: EthDate) -> tuple[str, str, str]:
    """Return ``(amharic_geez_line, english_line, gregorian_line)`` using kenat."""
    k = eth.to_kenat()
    am_line = f"{k.format({'lang': 'amharic', 'show_weekday': True})} ({k.format_in_geez_amharic()})"
    en_line = k.format({"lang": "english", "show_weekday": True})
    gc = eth.to_gregorian()
    greg_line = gc.strftime("%A, %B %d, %Y")
    return am_line, en_line, greg_line


@lru_cache(maxsize=32)
def get_bahire_hasab_summary(year: int) -> BahireHasabSummary:
    """Return annual Bahire Hasab summary from kenat in both languages."""
    en = get_bahire_hasab(year, lang="english")
    am = get_bahire_hasab(year, lang="amharic")
    nin = en["nineveh"]
    fasika_raw = en.get("movableFeasts", {}).get("fasika", {}).get("ethiopian")
    fasika_eth = (
        EthDate(fasika_raw["year"], fasika_raw["month"], fasika_raw["day"])
        if fasika_raw
        else None
    )
    return BahireHasabSummary(
        year=year,
        amete_alem=en["ameteAlem"],
        evangelist_en=en["evangelist"]["name"],
        evangelist_am=am["evangelist"]["name"],
        new_year_day_en=en["newYear"]["dayName"],
        new_year_day_am=am["newYear"]["dayName"],
        abektie=en["abektie"],
        metqi=en["metqi"],
        wenber=en["wenber"],
        medeb=en["medeb"],
        nineveh=EthDate(nin["year"], nin["month"], nin["day"]),
        fasika=fasika_eth,
    )


def _merge_holidays(am_list: list[dict], en_list: list[dict]) -> tuple[HolidayInfo, ...]:
    en_by_key = {item["key"]: item for item in en_list}
    merged: list[HolidayInfo] = []
    for am in am_list:
        key = am["key"]
        en = en_by_key.get(key, am)
        ed = am["ethiopian"]
        merged.append(
            HolidayInfo(
                key=key,
                eth_date=EthDate(ed["year"], ed["month"], ed["day"]),
                name_am=am["name"],
                name_en=en["name"],
                description_en=(en.get("description") or "").replace("\n", " ").strip(),
                tags=tuple(am.get("tags") or ()),
                movable=bool(am.get("movable", False)),
            )
        )
    return tuple(merged)


@lru_cache(maxsize=64)
def get_holidays_for_month(year: int, month: int) -> tuple[HolidayInfo, ...]:
    """Return all Ethiopian holidays occurring in ``(year, month)``."""
    am_list = get_holidays_in_month(year, month, lang="amharic")
    en_list = get_holidays_in_month(year, month, lang="english")
    return _merge_holidays(am_list, en_list)


@lru_cache(maxsize=16)
def get_all_holidays_for_year(year: int) -> tuple[HolidayInfo, ...]:
    """Return all Ethiopian holidays in ``year`` (E.C.)."""
    am_list = get_holidays_for_year(year, lang="amharic")
    en_list = get_holidays_for_year(year, lang="english")
    return _merge_holidays(am_list, en_list)


@lru_cache(maxsize=128)
def _fasting_label(fast_key: str, year: int) -> FastingInfo:
    am = get_fasting_info(fast_key, year, lang="amharic") or {}
    en = get_fasting_info(fast_key, year, lang="english") or {}
    return FastingInfo(
        key=fast_key,
        name_am=am.get("name", fast_key),
        name_en=en.get("name", fast_key),
    )


@lru_cache(maxsize=64)
def get_fasting_map_for_month(year: int, month: int) -> dict[int, tuple[FastingInfo, ...]]:
    """Map day-of-month -> active fasting periods via kenat."""
    by_day: dict[int, list[FastingInfo]] = {}
    for fk in PERIOD_FASTING_KEYS:
        days = get_fasting_days(fk, year, month) or []
        if not days:
            continue
        label = _fasting_label(fk, year)
        for day_num in days:
            by_day.setdefault(day_num, []).append(label)
    return {d: tuple(items) for d, items in by_day.items()}


def get_day_fastings(eth: EthDate) -> tuple[FastingInfo, ...]:
    """Return all fasting periods (including Wed/Fri Tsome Dihnet) for a date."""
    items = list(get_fasting_map_for_month(eth.year, eth.month).get(eth.day, ()))
    if is_tsome_dihnet_fast_day({"year": eth.year, "month": eth.month, "day": eth.day}):
        items.append(_fasting_label(FastingKeys.TSOME_DIHENET, eth.year))
    # Deduplicate preserving order
    seen: set[str] = set()
    unique: list[FastingInfo] = []
    for item in items:
        if item.key not in seen:
            seen.add(item.key)
            unique.append(item)
    return tuple(unique)


def get_day_details(eth: EthDate) -> tuple[tuple[HolidayInfo, ...], tuple[FastingInfo, ...]]:
    """Return ``(holidays, fastings)`` for a single Ethiopian date."""
    holidays = tuple(
        h for h in get_holidays_for_month(eth.year, eth.month) if h.eth_date.day == eth.day
    )
    fastings = get_day_fastings(eth)
    return holidays, fastings


def get_month_view(
    year: int,
    month: int,
    event_days: Iterable[int] = (),
    today: EthDate | None = None,
) -> MonthView:
    """Build a Monday-first 7-column ``MonthView`` backed by ``kenat.MonthGrid``."""
    if not (1 <= month <= 13):
        raise ValueError(f"Ethiopian month must be between 1 and 13, got {month}")

    today_ref = today or today_ethiopian()
    event_day_set = set(event_days)
    raw = MonthGrid({"year": year, "month": month, "weekStart": 1}).generate()

    holidays_by_day: dict[int, list[HolidayInfo]] = {}
    for h in get_holidays_for_month(year, month):
        holidays_by_day.setdefault(h.eth_date.day, []).append(h)

    fasting_map = get_fasting_map_for_month(year, month)
    dihnet_label = _fasting_label(FastingKeys.TSOME_DIHENET, year)

    weeks: list[tuple[CalendarDay | None, ...]] = []
    real_dates: list[CalendarDay] = []
    for row in raw["days"]:
        week_cells: list[CalendarDay | None] = []
        for cell in row:
            if cell is None:
                week_cells.append(None)
                continue
            d_num = int(cell["ethiopian"]["day"])
            eth = EthDate(year, month, d_num)
            g_raw = cell["gregorian"]
            greg = date(int(g_raw["year"]), int(g_raw["month"]), int(g_raw["day"]))
            weekday = int(cell["weekday"])
            fast_list = list(fasting_map.get(d_num, ()))
            if is_tsome_dihnet_fast_day({"year": year, "month": month, "day": d_num}):
                if all(f.key != FastingKeys.TSOME_DIHENET for f in fast_list):
                    fast_list.append(dihnet_label)
            day_obj = CalendarDay(
                eth=eth,
                greg=greg,
                weekday=weekday,
                is_today=(eth == today_ref),
                is_weekend=(weekday in (0, 6)),
                holidays=tuple(holidays_by_day.get(d_num, ())),
                fastings=tuple(fast_list),
                has_events=(d_num in event_day_set),
            )
            week_cells.append(day_obj)
            real_dates.append(day_obj)
        weeks.append(tuple(week_cells))

    first_g = real_dates[0].greg
    last_g = real_dates[-1].greg
    if first_g.year == last_g.year:
        if first_g.month == last_g.month:
            greg_span = f"{first_g.strftime('%b')} {first_g.day}–{last_g.day}, {first_g.year}"
        else:
            greg_span = (
                f"{first_g.strftime('%b')} {first_g.day} – "
                f"{last_g.strftime('%b')} {last_g.day}, {first_g.year}"
            )
    else:
        greg_span = (
            f"{first_g.strftime('%b')} {first_g.day}, {first_g.year} – "
            f"{last_g.strftime('%b')} {last_g.day}, {last_g.year}"
        )

    return MonthView(
        year=year,
        month=month,
        month_name_en=MONTH_NAMES["english"][month - 1],
        month_name_am=MONTH_NAMES["amharic"][month - 1],
        days_in_month=len(real_dates),
        is_leap_year=is_ethiopian_leap_year(year),
        weeks=tuple(weeks),
        gregorian_span=greg_span,
        bahire_hasab=get_bahire_hasab_summary(year),
    )


def get_upcoming_holidays(
    days_ahead: int = 7,
    today: EthDate | None = None,
) -> list[tuple[int, HolidayInfo]]:
    """Return ``(days_until, HolidayInfo)`` for holidays within ``[0, days_ahead]``."""
    base = today or today_ethiopian()
    base_k = base.to_kenat()
    years = {base.year, base.year + 1}
    upcoming: list[tuple[int, HolidayInfo]] = []
    for yr in sorted(years):
        for h in get_all_holidays_for_year(yr):
            delta = h.eth_date.to_kenat().diff_in_days(base_k)
            # Ensure signed delta (check ordering against Gregorian dates)
            signed = (h.eth_date.to_gregorian() - base.to_gregorian()).days
            if 0 <= signed <= days_ahead:
                _ = delta  # kenat diff exercised; signed handles before/after
                upcoming.append((signed, h))
    upcoming.sort(key=lambda item: (item[0], item[1].name_en))
    return upcoming
