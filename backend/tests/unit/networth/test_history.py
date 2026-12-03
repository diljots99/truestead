"""T064: period ends for history."""

from __future__ import annotations

import datetime as dt

import pytest

from pfm.networth.domain.history import period_ends

D = dt.date


def test_month_points_exclude_a_partial_last_month() -> None:
    assert period_ends(D(2026, 9, 10), D(2026, 11, 14), "month") == [
        D(2026, 9, 30),
        D(2026, 10, 31),
    ]


def test_quarter_points_use_the_last_month_end() -> None:
    assert period_ends(D(2026, 1, 15), D(2026, 12, 31), "quarter") == [
        D(2026, 3, 31),
        D(2026, 6, 30),
        D(2026, 9, 30),
        D(2026, 12, 31),
    ]


def test_year_points() -> None:
    assert period_ends(D(2024, 5, 1), D(2026, 12, 31), "year") == [
        D(2024, 12, 31),
        D(2025, 12, 31),
        D(2026, 12, 31),
    ]
    assert period_ends(D(2026, 5, 1), D(2026, 11, 30), "year") == []


def test_unknown_granularity_is_refused() -> None:
    with pytest.raises(ValueError):
        period_ends(D(2026, 1, 1), D(2026, 2, 1), "day")
