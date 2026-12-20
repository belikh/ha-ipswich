"""Tests for pure manual waste collection schedule calculations."""

from __future__ import annotations

from datetime import date

import pytest

from custom_components.ipswich.waste import (
    BIN_GENERAL,
    BIN_ORGANICS,
    BIN_RECYCLING,
    EPOCH,
    bins_for_date,
    collection_type,
    is_organics_week,
    is_recycle_week,
    next_collection_date,
    next_organics_date,
    next_recycle_date,
    normalise_recycle_week,
    normalise_weekday,
    organics_out_tonight,
    put_bins_out_tonight,
    recycling_out_tonight,
    this_week_bins,
    upcoming_events,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (" tuesday ", "TUESDAY"),
        ("Friday", "FRIDAY"),
        ("", None),
        ("Funday", None),
        (None, None),
    ],
)
def test_normalise_weekday(raw, expected) -> None:
    assert normalise_weekday(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("week 1", "WEEK 1"),
        (" WEEK 2 ", "WEEK 2"),
        ("WEEK 3", None),
        ("", None),
        (None, None),
    ],
)
def test_normalise_recycle_week(raw, expected) -> None:
    assert normalise_recycle_week(raw) == expected


def test_next_collection_date() -> None:
    # Monday 2026-04-13
    assert next_collection_date("MONDAY", date(2026, 4, 13)) == date(2026, 4, 13)
    assert next_collection_date("TUESDAY", date(2026, 4, 13)) == date(2026, 4, 14)
    assert next_collection_date("INVALID", date(2026, 4, 13)) is None


def test_fortnightly_alternation_from_epoch() -> None:
    assert is_recycle_week("WEEK 1", EPOCH) is True
    assert is_organics_week("WEEK 1", EPOCH) is False
    assert is_recycle_week("WEEK 2", EPOCH) is False
    assert is_organics_week("WEEK 2", EPOCH) is True
    assert is_recycle_week("WEEK 1", date(2026, 1, 12)) is False
    assert is_organics_week("WEEK 1", date(2026, 1, 12)) is True
    assert is_recycle_week(None, EPOCH) is False
    assert is_organics_week(None, EPOCH) is False


def test_next_recycle_and_organics_dates() -> None:
    # 2026-04-13 is 14 weeks after EPOCH -> WEEK 1
    monday = date(2026, 4, 13)
    assert next_recycle_date("TUESDAY", "WEEK 1", monday) == date(2026, 4, 14)
    assert next_organics_date("TUESDAY", "WEEK 1", monday) == date(2026, 4, 21)
    assert next_recycle_date("TUESDAY", "WEEK 2", monday) == date(2026, 4, 21)
    assert next_organics_date("TUESDAY", "WEEK 2", monday) == date(2026, 4, 14)
    assert next_recycle_date("TUESDAY", None, monday) is None
    assert next_organics_date("TUESDAY", None, monday) is None


def test_bins_for_date_and_this_week_bins() -> None:
    tuesday_w1 = date(2026, 4, 14)
    tuesday_w2 = date(2026, 4, 21)
    assert bins_for_date("TUESDAY", "WEEK 1", date(2026, 4, 13)) == ()
    assert bins_for_date("TUESDAY", "WEEK 1", tuesday_w1) == (
        BIN_GENERAL,
        BIN_RECYCLING,
    )
    assert bins_for_date("TUESDAY", "WEEK 1", tuesday_w2) == (BIN_GENERAL, BIN_ORGANICS)
    assert bins_for_date("TUESDAY", None, tuesday_w1) == (BIN_GENERAL,)
    assert this_week_bins("TUESDAY", "WEEK 1", date(2026, 4, 13)) == (
        BIN_GENERAL,
        BIN_RECYCLING,
    )
    assert collection_type("TUESDAY", "WEEK 1", date(2026, 4, 13)) == BIN_RECYCLING
    assert collection_type("TUESDAY", "WEEK 2", date(2026, 4, 13)) == BIN_ORGANICS
    assert collection_type("TUESDAY", None, date(2026, 4, 13)) == "General Waste only"
    assert collection_type(None, None, date(2026, 4, 13)) == "Unknown"


def test_tonight_helpers() -> None:
    monday = date(2026, 4, 13)
    assert put_bins_out_tonight("TUESDAY", monday) is True
    assert put_bins_out_tonight("WEDNESDAY", monday) is False
    assert recycling_out_tonight("TUESDAY", "WEEK 1", monday) is True
    assert organics_out_tonight("TUESDAY", "WEEK 1", monday) is False
    assert recycling_out_tonight("TUESDAY", "WEEK 2", monday) is False
    assert organics_out_tonight("TUESDAY", "WEEK 2", monday) is True


def test_upcoming_events_span_and_edge_cases() -> None:
    events = upcoming_events("TUESDAY", "WEEK 1", date(2026, 4, 13), date(2026, 4, 28))
    assert [ev.start_date for ev in events] == [
        date(2026, 4, 14),
        date(2026, 4, 21),
        date(2026, 4, 28),
    ]
    assert events[0].end_date == date(2026, 4, 15)
    assert events[0].bins == (BIN_GENERAL, BIN_RECYCLING)
    assert events[1].bins == (BIN_GENERAL, BIN_ORGANICS)
    assert (
        upcoming_events("TUESDAY", "WEEK 1", date(2026, 4, 28), date(2026, 4, 13)) == []
    )
    assert upcoming_events(None, "WEEK 1", date(2026, 4, 13), date(2026, 4, 28)) == []
