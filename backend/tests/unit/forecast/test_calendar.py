import datetime as dt

import pytest

from pfm.forecast.domain import calendar as c

D = dt.date


def test_add_months_clamps_to_month_end():
    assert c.add_months(D(2026, 1, 31), 1) == D(2026, 2, 28)
    assert c.add_months(D(2028, 1, 31), 1) == D(2028, 2, 29)
    assert c.add_months(D(2026, 11, 15), 3) == D(2027, 2, 15)
    assert c.add_months(D(2026, 3, 15), -3) == D(2025, 12, 15)


@pytest.mark.parametrize(
    ("day", "start", "end"),
    [
        (D(2026, 3, 31), D(2025, 4, 1), D(2026, 3, 31)),
        (D(2026, 4, 1), D(2026, 4, 1), D(2027, 3, 31)),
        (D(2026, 12, 2), D(2026, 4, 1), D(2027, 3, 31)),
    ],
)
def test_indian_financial_year(day, start, end):
    assert c.fy_start(day) == start
    assert c.fy_end(day) == end


def test_working_days():
    assert c.is_working_day(D(2026, 12, 2))  # Wednesday
    assert not c.is_working_day(D(2026, 12, 6))  # Sunday
    assert c.is_working_day(D(2026, 12, 5))  # 1st Saturday
    assert not c.is_working_day(D(2026, 12, 12))  # 2nd Saturday
    assert c.is_working_day(D(2026, 12, 19))  # 3rd Saturday
    assert not c.is_working_day(D(2026, 12, 26))  # 4th Saturday


def test_minus_working_days_skips_non_working():
    assert c.minus_working_days(D(2026, 12, 14), 1) == D(2026, 12, 11)  # Monday back over weekend
    assert c.minus_working_days(D(2026, 12, 9), 0) == D(2026, 12, 9)
    assert c.minus_working_days(D(2026, 12, 9), 2) == D(2026, 12, 7)


def test_window_helpers_and_keys():
    assert c.within_window(D(2026, 12, 4), D(2026, 12, 1), 3)
    assert not c.within_window(D(2026, 12, 5), D(2026, 12, 1), 3)
    assert c.each_day(D(2026, 12, 1), D(2026, 12, 3)) == [
        D(2026, 12, 1),
        D(2026, 12, 2),
        D(2026, 12, 3),
    ]
    assert c.each_day(D(2026, 12, 3), D(2026, 12, 1)) == []
    assert c.month_key(D(2026, 2, 9)) == "2026-02"
    assert c.first_of_month("2026-02") == D(2026, 2, 1)
    assert c.month_end(D(2026, 2, 9)) == D(2026, 2, 28)


def test_recurrence_dates():
    f = D(2026, 12, 31)
    assert c.recurrence_dates(f, "one_off", D(2026, 12, 1), D(2027, 1, 1)) == [f]
    assert c.recurrence_dates(f, "one_off", D(2027, 1, 1), D(2027, 2, 1)) == []
    assert c.recurrence_dates(f, "monthly", D(2026, 12, 1), D(2027, 3, 1)) == [
        f,
        D(2027, 1, 31),
        D(2027, 2, 28),
    ]
    assert c.recurrence_dates(D(2026, 12, 1), "weekly", D(2026, 12, 8), D(2026, 12, 20)) == [
        D(2026, 12, 8),
        D(2026, 12, 15),
    ]
    assert c.recurrence_dates(f, "quarterly", D(2026, 12, 1), D(2027, 12, 31), D(2027, 7, 1)) == [
        f,
        D(2027, 3, 31),
        D(2027, 6, 30),
    ]
    assert c.recurrence_dates(f, "yearly", D(2026, 12, 1), D(2028, 1, 31)) == [f, D(2027, 12, 31)]
