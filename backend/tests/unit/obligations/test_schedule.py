"""T009: schedule generation, month-end clamping with the anchor kept."""

from __future__ import annotations

import datetime as dt

import pytest

from pfm.obligations.domain.schedule import add_months, due_dates, step_months

D = dt.date


def test_monthly_clamps_to_month_end_and_returns_to_anchor_day() -> None:
    got = due_dates("monthly", None, D(2026, 1, 31), D(2026, 1, 1), D(2026, 4, 30))
    assert got == [D(2026, 1, 31), D(2026, 2, 28), D(2026, 3, 31), D(2026, 4, 30)]


def test_leap_year_february() -> None:
    assert add_months(D(2024, 1, 31), 1) == D(2024, 2, 29)
    assert add_months(D(2023, 1, 31), 1) == D(2023, 2, 28)


@pytest.mark.parametrize(
    ("kind", "interval", "expected"),
    [
        ("quarterly", None, [D(2026, 1, 10), D(2026, 4, 10), D(2026, 7, 10), D(2026, 10, 10)]),
        ("half_yearly", None, [D(2026, 1, 10), D(2026, 7, 10)]),
        ("yearly", None, [D(2026, 1, 10)]),
        ("every_n_months", 5, [D(2026, 1, 10), D(2026, 6, 10), D(2026, 11, 10)]),
    ],
)
def test_other_month_steps(kind, interval, expected) -> None:
    got = due_dates(kind, interval, D(2026, 1, 10), D(2026, 1, 1), D(2026, 12, 31))
    assert got == expected


def test_weekly_and_one_off() -> None:
    weekly = due_dates("weekly", None, D(2026, 1, 1), D(2026, 1, 8), D(2026, 1, 22))
    assert weekly == [D(2026, 1, 8), D(2026, 1, 15), D(2026, 1, 22)]
    assert due_dates("one_off", None, D(2026, 3, 3), D(2026, 1, 1), D(2026, 12, 31)) == [
        D(2026, 3, 3)
    ]
    assert due_dates("one_off", None, D(2026, 3, 3), D(2026, 4, 1), D(2026, 12, 31)) == []


def test_window_starts_after_anchor() -> None:
    got = due_dates("monthly", None, D(2026, 1, 5), D(2026, 3, 1), D(2026, 4, 30))
    assert got == [D(2026, 3, 5), D(2026, 4, 5)]


def test_bad_inputs() -> None:
    with pytest.raises(ValueError, match="Unknown"):
        due_dates("daily", None, D(2026, 1, 1), D(2026, 1, 1), D(2026, 2, 1))
    for bad in (None, 0, 61):
        with pytest.raises(ValueError, match="interval"):
            step_months("every_n_months", bad)
    assert step_months("weekly", None) is None
