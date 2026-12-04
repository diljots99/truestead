"""Named period resolution for the period picker and `GET /report-periods` (T007, T034)."""

from __future__ import annotations

import datetime as dt

import pytest

from pfm.reporting.domain.periods import PeriodError, named_label, resolve, resolve_named

d = dt.date


@pytest.mark.parametrize(
    ("kind", "year", "index", "start", "end", "label"),
    [
        ("month", 2026, 2, d(2026, 2, 1), d(2026, 2, 28), "Feb 2026"),
        ("quarter", 2026, 3, d(2026, 7, 1), d(2026, 9, 30), "2026-07-01 to 2026-09-30"),
        ("fy_quarter", 2026, 4, d(2027, 1, 1), d(2027, 3, 31), "Q4 FY 2026-27"),
        ("fy_quarter", 2026, 1, d(2026, 4, 1), d(2026, 6, 30), "Q1 FY 2026-27"),
        ("fy", 2025, 1, d(2025, 4, 1), d(2026, 3, 31), "FY 2025-26"),
        ("calendar_year", 2026, 1, d(2026, 1, 1), d(2026, 12, 31), "Calendar 2026"),
    ],
)
def test_named_periods(
    kind: str, year: int, index: int, start: dt.date, end: dt.date, label: str
) -> None:
    period = resolve_named(kind, year, index)
    assert (period.start, period.end) == (start, end)
    assert named_label(period) == label


@pytest.mark.parametrize(
    ("kind", "index"), [("month", 0), ("month", 13), ("quarter", 5), ("fy_quarter", 0)]
)
def test_numbers_out_of_range_are_refused(kind: str, index: int) -> None:
    with pytest.raises(PeriodError):
        resolve_named(kind, 2026, index)


def test_unknown_and_custom_kinds_are_refused() -> None:
    with pytest.raises(PeriodError):
        resolve_named("decade", 2026)
    with pytest.raises(PeriodError):
        resolve_named("custom", 2026)


def test_a_custom_period_is_labelled_by_its_dates() -> None:
    assert named_label(resolve("custom", start=d(2026, 5, 1), end=d(2026, 5, 9))) == (
        "2026-05-01 to 2026-05-09"
    )
