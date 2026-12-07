from __future__ import annotations

import datetime as dt
from decimal import Decimal

from pfm.optimizer.domain.capacity import capacity
from tests.unit.optimizer.fakes import checked_forecast, snapshot

D = Decimal


def test_golden_capacity_is_the_spec_case() -> None:
    r = capacity(snapshot())
    assert r.capacity == D("200310.00")
    assert (r.available_now, r.emergency_target, r.dues_30d) == (
        D("950000.00"),
        D("654690.00"),
        D("95000.00"),
    )
    assert r.limiting_reason == "tier" and r.forecast_capacity is None
    assert r.forecast_reason == "Not checked."


def test_forecast_dip_reduces_capacity_and_names_the_date() -> None:
    f = checked_forecast(
        (dt.date(2026, 12, 10), "500000", "0"), (dt.date(2027, 1, 15), "120000", "20000")
    )
    r = capacity(snapshot(forecast=f))
    assert r.capacity == D("100000.00")
    assert r.limiting_reason == "forecast" and r.limiting_date == dt.date(2027, 1, 15)


def test_forecast_above_tier_leaves_tier_limiting() -> None:
    f = checked_forecast((dt.date(2026, 12, 10), "900000", "0"))
    r = capacity(snapshot(forecast=f))
    assert r.capacity == D("200310.00") and r.limiting_reason == "tier"
    assert r.limiting_date is None


def test_capacity_never_negative_and_shortfall_reported() -> None:
    r = capacity(snapshot(available="500000"))
    assert r.capacity == 0
    assert r.shortfall == D("249690.00")


def test_unknown_reserve_or_liquidity_gives_zero_not_a_guess() -> None:
    for kwargs, part in (
        ({"emergency": None}, "emergency_target"),
        ({"available": None}, "liquidity"),
        ({"dues": None}, "dues_30d"),
    ):
        r = capacity(snapshot(**kwargs))  # type: ignore[arg-type]
        assert r.capacity == 0 and r.limiting_reason == "none"
        assert part in r.unknown_parts
    assert capacity(snapshot(notice=None)).unknown_parts == ("liquidity",)


def test_amount_above_capacity_returns_the_breach() -> None:
    f = checked_forecast((dt.date(2026, 12, 20), "250000", "0"))
    r = capacity(snapshot(forecast=f), D("300000"))
    assert r.breach is not None
    assert r.breach.reserve_shortfall == D("99690.00")
    assert r.breach.forecast_shortfall == D("50000.00")
    assert r.breach.first_breach_date == dt.date(2026, 12, 20)


def test_breach_without_forecast_and_within_capacity_none() -> None:
    r = capacity(snapshot(), D("250000"))
    assert r.breach is not None and r.breach.first_breach_date is None
    assert r.breach.forecast_shortfall == 0
    assert capacity(snapshot(), D("200310")).breach is None
    assert capacity(snapshot(available=None), D("1")).breach is not None


def test_notice_money_counts_and_is_shown() -> None:
    s = snapshot(available="500000", notice="400000")
    r = capacity(s)
    assert r.capacity == D("150310.00") and r.accessible_with_notice == D("400000.00")
