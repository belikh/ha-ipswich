"""Pure kerbside waste, recycling, and garden organics schedule calculations.

Ipswich City Council does not publish an open waste collection API (the mobile
app uses a proprietary backend). Residents can optionally configure their bin
day and alternating fortnightly recycle week to enable waste sensors, bin-night
alerts, and the waste calendar.
"""

from __future__ import annotations

from datetime import date, timedelta

from .models import WasteEvent

EPOCH = date(2026, 1, 5)  # Monday, anchor for WEEK 1

RECYCLE_WEEK_1 = "WEEK 1"
RECYCLE_WEEK_2 = "WEEK 2"

BIN_GENERAL = "General Waste"
BIN_RECYCLING = "Recycling"
BIN_ORGANICS = "Garden Organics"

_WEEKDAY_NAMES: dict[str, int] = {
    "MONDAY": 0,
    "TUESDAY": 1,
    "WEDNESDAY": 2,
    "THURSDAY": 3,
    "FRIDAY": 4,
    "SATURDAY": 5,
    "SUNDAY": 6,
}


def normalise_weekday(bin_day: str | None) -> str | None:
    """Return the upper-cased weekday name, or None if unset or invalid."""
    value = (bin_day or "").strip().upper()
    return value if value in _WEEKDAY_NAMES else None


def normalise_recycle_week(recycle_week: str | None) -> str | None:
    """Return 'WEEK 1' or 'WEEK 2', or None if unset or invalid."""
    value = (recycle_week or "").strip().upper()
    if value in (RECYCLE_WEEK_1, RECYCLE_WEEK_2):
        return value
    return None


def next_collection_date(bin_day: str | None, today: date) -> date | None:
    """Return the next date whose weekday matches *bin_day*.

    If *today* already matches, *today* is returned (collection today).
    """
    weekday = normalise_weekday(bin_day)
    if weekday is None:
        return None
    target = _WEEKDAY_NAMES[weekday]
    delta = (target - today.weekday()) % 7
    return today + timedelta(days=delta)


def is_recycle_week(
    recycle_week: str | None,
    on_date: date,
    epoch: date = EPOCH,
) -> bool:
    """Return True if *on_date* falls on the property's recycling fortnight."""
    value = normalise_recycle_week(recycle_week)
    if value is None:
        return False
    weeks = (on_date - epoch).days // 7
    in_week_1 = weeks % 2 == 0
    return in_week_1 == (value == RECYCLE_WEEK_1)


def is_organics_week(
    recycle_week: str | None,
    on_date: date,
    epoch: date = EPOCH,
) -> bool:
    """Return True if *on_date* falls on the garden organics fortnight."""
    if normalise_recycle_week(recycle_week) is None:
        return False
    return not is_recycle_week(recycle_week, on_date, epoch)


def next_recycle_date(
    bin_day: str | None,
    recycle_week: str | None,
    today: date,
    epoch: date = EPOCH,
) -> date | None:
    """Return the next recycling collection date, or None if unset or invalid."""
    if normalise_recycle_week(recycle_week) is None:
        return None
    nxt = next_collection_date(bin_day, today)
    if nxt is None:
        return None
    if is_recycle_week(recycle_week, nxt, epoch):
        return nxt
    return nxt + timedelta(days=7)


def next_organics_date(
    bin_day: str | None,
    recycle_week: str | None,
    today: date,
    epoch: date = EPOCH,
) -> date | None:
    """Return the next garden organics collection date, or None if unset."""
    if normalise_recycle_week(recycle_week) is None:
        return None
    nxt = next_collection_date(bin_day, today)
    if nxt is None:
        return None
    if is_organics_week(recycle_week, nxt, epoch):
        return nxt
    return nxt + timedelta(days=7)


def bins_for_date(
    bin_day: str | None,
    recycle_week: str | None,
    on_date: date,
    epoch: date = EPOCH,
) -> tuple[str, ...]:
    """Return the bins collected on *on_date* (empty if not a bin day)."""
    weekday = normalise_weekday(bin_day)
    if weekday is None or on_date.weekday() != _WEEKDAY_NAMES[weekday]:
        return ()
    if normalise_recycle_week(recycle_week) is None:
        return (BIN_GENERAL,)
    if is_recycle_week(recycle_week, on_date, epoch):
        return (BIN_GENERAL, BIN_RECYCLING)
    return (BIN_GENERAL, BIN_ORGANICS)


def this_week_bins(
    bin_day: str | None,
    recycle_week: str | None,
    today: date,
    epoch: date = EPOCH,
) -> tuple[str, ...]:
    """Return the bins due on the next collection day from *today*."""
    nxt = next_collection_date(bin_day, today)
    if nxt is None:
        return ()
    return bins_for_date(bin_day, recycle_week, nxt, epoch)


def put_bins_out_tonight(bin_day: str | None, today: date) -> bool:
    """Return True if bins go out tonight for tomorrow's collection."""
    tomorrow = today + timedelta(days=1)
    return next_collection_date(bin_day, tomorrow) == tomorrow


def recycling_out_tonight(
    bin_day: str | None,
    recycle_week: str | None,
    today: date,
    epoch: date = EPOCH,
) -> bool:
    """Return True if the recycling bin goes out tonight."""
    tomorrow = today + timedelta(days=1)
    return next_recycle_date(bin_day, recycle_week, tomorrow, epoch) == tomorrow


def organics_out_tonight(
    bin_day: str | None,
    recycle_week: str | None,
    today: date,
    epoch: date = EPOCH,
) -> bool:
    """Return True if the garden organics bin goes out tonight."""
    tomorrow = today + timedelta(days=1)
    return next_organics_date(bin_day, recycle_week, tomorrow, epoch) == tomorrow


def collection_type(
    bin_day: str | None,
    recycle_week: str | None,
    on_date: date,
    epoch: date = EPOCH,
) -> str:
    """Return 'Recycling', 'Garden Organics', 'General Waste only', or 'Unknown'."""
    bins = this_week_bins(bin_day, recycle_week, on_date, epoch)
    if not bins:
        return "Unknown"
    if BIN_RECYCLING in bins:
        return BIN_RECYCLING
    if BIN_ORGANICS in bins:
        return BIN_ORGANICS
    return "General Waste only"


def upcoming_events(
    bin_day: str | None,
    recycle_week: str | None,
    start: date,
    end: date,
    epoch: date = EPOCH,
) -> list[WasteEvent]:
    """Return all waste collection events between *start* and *end* inclusive."""
    if end < start:
        return []
    first = next_collection_date(bin_day, start)
    if first is None:
        return []
    events: list[WasteEvent] = []
    current = first
    while current <= end:
        bins = bins_for_date(bin_day, recycle_week, current, epoch)
        summary = " & ".join(bins)
        description = f"Ipswich City Council kerbside collection: {', '.join(bins)}."
        events.append(
            WasteEvent(
                start_date=current,
                end_date=current + timedelta(days=1),
                summary=summary,
                description=description,
                bins=bins,
            )
        )
        current += timedelta(days=7)
    return events
