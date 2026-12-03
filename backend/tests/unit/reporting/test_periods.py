import datetime as dt

import pytest

from pfm.reporting.domain.periods import (
    Period,
    PeriodError,
    PeriodKind,
    fy_start_year,
    month_keys,
    months_in,
    previous_period,
    resolve,
    same_period_last_year,
    validate,
)

d = dt.date


def test_month_and_calendar_quarter():
    assert resolve("month", d(2026, 2, 10)) == Period(
        PeriodKind.MONTH, d(2026, 2, 1), d(2026, 2, 28)
    )
    assert resolve("month", d(2024, 2, 10)).end == d(2024, 2, 29)
    q = resolve("quarter", d(2026, 5, 5))
    assert (q.start, q.end) == (d(2026, 4, 1), d(2026, 6, 30))


def test_financial_year_and_fy_quarters():
    fy = resolve("fy", d(2027, 2, 1))
    assert (fy.start, fy.end) == (d(2026, 4, 1), d(2027, 3, 31))
    assert fy_start_year(d(2026, 3, 31)) == 2025
    q1 = resolve("fy_quarter", d(2026, 5, 1))
    assert (q1.start, q1.end) == (d(2026, 4, 1), d(2026, 6, 30))
    q3 = resolve("fy_quarter", d(2026, 12, 31))
    assert (q3.start, q3.end) == (d(2026, 10, 1), d(2026, 12, 31))
    q4 = resolve("fy_quarter", d(2027, 3, 1))
    assert (q4.start, q4.end) == (d(2027, 1, 1), d(2027, 3, 31))


def test_calendar_year_and_custom():
    assert resolve("calendar_year", d(2026, 7, 1)).end == d(2026, 12, 31)
    c = resolve("custom", start=d(2026, 1, 5), end=d(2026, 1, 9))
    assert c.kind is PeriodKind.CUSTOM


@pytest.mark.parametrize(
    "args",
    [
        ("custom", None, {}),
        ("custom", None, {"start": d(2026, 2, 1), "end": d(2026, 1, 1)}),
        ("month", None, {}),
        ("weekly", d(2026, 1, 1), {}),
    ],
)
def test_bad_periods(args):
    kind, anchor, kw = args
    with pytest.raises(PeriodError):
        resolve(kind, anchor, **kw)


def test_to_date_flag():
    p = resolve("month", d(2026, 12, 3))
    assert p.is_to_date(d(2026, 12, 1))
    assert not p.is_to_date(d(2027, 1, 1))
    assert "2026-12-01" in p.label()


def test_validate():
    assert validate(resolve("fy", d(2026, 5, 1)))
    with pytest.raises(PeriodError):
        validate(Period(PeriodKind.FY, d(2026, 4, 2), d(2027, 3, 31)))
    with pytest.raises(PeriodError):
        validate(Period(PeriodKind.CUSTOM, d(2026, 2, 1), d(2026, 1, 1)))
    assert validate(Period(PeriodKind.CUSTOM, d(2026, 1, 2), d(2026, 1, 3)))


def test_months_in_clips_custom_ranges():
    p = Period(PeriodKind.CUSTOM, d(2026, 1, 15), d(2026, 3, 10))
    assert months_in(p) == [
        (d(2026, 1, 15), d(2026, 1, 31)),
        (d(2026, 2, 1), d(2026, 2, 28)),
        (d(2026, 3, 1), d(2026, 3, 10)),
    ]
    assert month_keys(p) == ["2026-01", "2026-02", "2026-03"]


def test_previous_and_last_year():
    m = resolve("month", d(2026, 1, 10))
    assert previous_period(m) == resolve("month", d(2025, 12, 1))
    c = Period(PeriodKind.CUSTOM, d(2026, 1, 11), d(2026, 1, 20))
    assert previous_period(c) == Period(PeriodKind.CUSTOM, d(2026, 1, 1), d(2026, 1, 10))
    feb = resolve("month", d(2024, 2, 1))
    assert same_period_last_year(feb) == Period(PeriodKind.MONTH, d(2023, 2, 1), d(2023, 2, 28))
    leap = Period(PeriodKind.CUSTOM, d(2024, 2, 29), d(2024, 3, 5))
    assert same_period_last_year(leap).start == d(2023, 2, 28)
