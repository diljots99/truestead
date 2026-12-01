"""T071: schedule generation for every frequency, the due day, end date and occurrence limit."""

from __future__ import annotations

import datetime as dt

import pytest

from pfm.ledger.domain.schedules import Schedule, ScheduleError, occurrences

D = dt.date


def test_weekly_repeats_every_seven_days() -> None:
    s = Schedule("weekly", D(2026, 11, 2))
    assert occurrences(s, D(2026, 11, 30)) == [
        D(2026, 11, 2),
        D(2026, 11, 9),
        D(2026, 11, 16),
        D(2026, 11, 23),
        D(2026, 11, 30),
    ]


def test_monthly_uses_the_due_day_and_starts_with_the_first_one_on_or_after_the_start() -> None:
    s = Schedule("monthly", D(2026, 11, 20), anchor_day=5)
    assert occurrences(s, D(2027, 2, 28)) == [D(2026, 12, 5), D(2027, 1, 5), D(2027, 2, 5)]
    same_day = Schedule("monthly", D(2026, 11, 5), anchor_day=5)
    assert occurrences(same_day, D(2026, 12, 31)) == [D(2026, 11, 5), D(2026, 12, 5)]


def test_monthly_without_a_due_day_follows_the_start_day() -> None:
    assert occurrences(Schedule("monthly", D(2026, 1, 15)), D(2026, 3, 31)) == [
        D(2026, 1, 15),
        D(2026, 2, 15),
        D(2026, 3, 15),
    ]


def test_a_due_day_beyond_the_month_end_falls_on_the_last_day() -> None:
    s = Schedule("monthly", D(2026, 1, 31))
    assert occurrences(s, D(2026, 4, 30)) == [
        D(2026, 1, 31),
        D(2026, 2, 28),
        D(2026, 3, 31),
        D(2026, 4, 30),
    ]
    assert occurrences(Schedule("monthly", D(2027, 12, 31)), D(2028, 2, 29))[-1] == D(2028, 2, 29)


def test_quarterly_yearly_and_every_n_months() -> None:
    assert occurrences(Schedule("quarterly", D(2026, 1, 10)), D(2026, 12, 31)) == [
        D(2026, 1, 10),
        D(2026, 4, 10),
        D(2026, 7, 10),
        D(2026, 10, 10),
    ]
    assert occurrences(Schedule("yearly", D(2024, 2, 29)), D(2028, 12, 31)) == [
        D(2024, 2, 29),
        D(2025, 2, 28),
        D(2026, 2, 28),
        D(2027, 2, 28),
        D(2028, 2, 29),
    ]
    assert occurrences(
        Schedule("every_n_months", D(2026, 1, 1), interval_n=5), D(2026, 12, 31)
    ) == [D(2026, 1, 1), D(2026, 6, 1), D(2026, 11, 1)]


def test_every_n_days() -> None:
    s = Schedule("every_n_days", D(2026, 11, 1), interval_n=10)
    assert occurrences(s, D(2026, 11, 30)) == [D(2026, 11, 1), D(2026, 11, 11), D(2026, 11, 21)]


def test_end_date_is_inclusive_and_the_limit_stops_the_series() -> None:
    ended = Schedule("monthly", D(2026, 1, 5), end_date=D(2026, 3, 5))
    assert occurrences(ended, D(2026, 12, 31)) == [D(2026, 1, 5), D(2026, 2, 5), D(2026, 3, 5)]
    limited = Schedule("weekly", D(2026, 1, 5), occurrence_limit=2)
    assert occurrences(limited, D(2026, 12, 31)) == [D(2026, 1, 5), D(2026, 1, 12)]


def test_the_limit_counts_from_the_first_occurrence_even_when_asking_for_later_dates() -> None:
    s = Schedule("weekly", D(2026, 1, 5), occurrence_limit=3)
    assert occurrences(s, D(2026, 12, 31), after=D(2026, 1, 12)) == [D(2026, 1, 12), D(2026, 1, 19)]
    assert occurrences(s, D(2026, 12, 31), after=D(2026, 6, 1)) == []


def test_nothing_is_generated_past_the_horizon_or_before_it_starts() -> None:
    assert occurrences(Schedule("monthly", D(2027, 1, 1)), D(2026, 12, 31)) == []


@pytest.mark.parametrize(
    "schedule",
    [
        Schedule("fortnightly", D(2026, 1, 1)),
        Schedule("every_n_days", D(2026, 1, 1)),
        Schedule("every_n_months", D(2026, 1, 1), interval_n=0),
        Schedule("monthly", D(2026, 1, 1), interval_n=2),
        Schedule("weekly", D(2026, 1, 1), anchor_day=5),
        Schedule("monthly", D(2026, 1, 1), anchor_day=32),
        Schedule("monthly", D(2026, 1, 1), end_date=D(2025, 1, 1)),
        Schedule("monthly", D(2026, 1, 1), occurrence_limit=0),
    ],
)
def test_invalid_schedules_are_refused_in_plain_words(schedule: Schedule) -> None:
    with pytest.raises(ScheduleError):
        occurrences(schedule, D(2026, 12, 31))
