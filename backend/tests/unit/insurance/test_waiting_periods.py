import datetime as dt

import pytest

from pfm.insurance.domain import waiting_periods as wp
from pfm.insurance.domain.types import RuleError

D = dt.date


def test_days_months_years():
    assert wp.end_date(D(2026, 1, 1), 30, "days") == D(2026, 1, 31)
    assert wp.end_date(D(2026, 1, 15), 3, "months") == D(2026, 4, 15)
    assert wp.end_date(D(2026, 1, 15), 2, "years") == D(2028, 1, 15)


def test_month_end_clamp_and_leap_day():
    assert wp.end_date(D(2026, 1, 31), 1, "months") == D(2026, 2, 28)
    assert wp.end_date(D(2028, 1, 31), 1, "months") == D(2028, 2, 29)
    assert wp.end_date(D(2024, 2, 29), 1, "years") == D(2025, 2, 28)
    assert wp.end_date(D(2024, 2, 29), 4, "years") == D(2028, 2, 29)


def test_invalid():
    with pytest.raises(RuleError):
        wp.end_date(D(2026, 1, 1), 0, "days")
    with pytest.raises(RuleError):
        wp.end_date(D(2026, 1, 1), 1, "weeks")


def test_view_uses_continuity_date_and_running_flag():
    kwargs = dict(
        kind="pre_existing",
        label=None,
        person_id=None,
        value=2,
        unit="years",
        original_start=D(2025, 6, 1),
    )
    ported = wp.view(**kwargs, continuity_date=D(2022, 6, 1), today=D(2026, 1, 1))
    assert (ported.start, ported.ends_on, ported.running, ported.basis) == (
        D(2022, 6, 1),
        D(2024, 6, 1),
        False,
        "continuity_date",
    )
    fresh = wp.view(**kwargs, continuity_date=None, today=D(2026, 1, 1))
    assert (fresh.ends_on, fresh.running, fresh.basis) == (D(2027, 6, 1), True, "policy_start")
    on_end = wp.view(**kwargs, continuity_date=None, today=D(2027, 6, 1))
    assert on_end.running is False
