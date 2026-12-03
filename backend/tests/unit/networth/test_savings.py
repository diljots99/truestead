"""T051: savings arithmetic."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

from pfm.networth.domain import cash_flow as cf

D = dt.date


def test_the_spec_example_is_30_percent() -> None:
    assert cf.savings_rate(Decimal("100000"), Decimal("70000")) == Decimal("0.3000")


def test_not_applicable_when_income_is_zero_or_negative() -> None:
    assert cf.savings_rate(Decimal(0), Decimal("10")) is None
    assert cf.savings_rate(Decimal("-5"), Decimal("10")) is None


def test_negative_rate_when_spending_exceeds_income() -> None:
    assert cf.savings_rate(Decimal("100"), Decimal("150")) == Decimal("-0.5000")


def test_rounding_is_half_up_at_four_places() -> None:
    assert cf.savings_rate(Decimal("30000"), Decimal("10000")) == Decimal("0.6667")
    assert cf.savings_rate(Decimal("160000"), Decimal("159990")) == Decimal(
        "0.0001"
    )  # 0.0000625 -> 0.0001
    assert cf.savings_rate(Decimal("80000"), Decimal("79990")) == Decimal(
        "0.0001"
    )  # 0.000125 -> 0.0001


@given(st.integers(1, 10**9), st.integers(0, 10**9))
def test_rate_is_exactly_the_ratio_to_four_places(income: int, expenses: int) -> None:
    rate = cf.savings_rate(Decimal(income), Decimal(expenses))
    assert rate is not None
    assert abs(rate - (Decimal(income) - expenses) / income) <= Decimal("0.00005")


def test_month_to_date_flag() -> None:
    assert cf.is_month_to_date("2026-11", D(2026, 11, 14))
    assert not cf.is_month_to_date("2026-10", D(2026, 11, 14))


def test_build_adds_counted_contributions_and_keeps_both_rates() -> None:
    contributions = [
        cf.ContributionAmount("epf_employee", Decimal("6000")),
        cf.ContributionAmount("epf_employer", Decimal("6000")),
        cf.ContributionAmount("eps_employer", Decimal("1250"), counted=False),
        cf.ContributionAmount("nps_employee", None),
    ]
    flow = cf.build(
        "2026-11",
        D(2026, 11, 30),
        Decimal("100000"),
        Decimal("70000"),
        contributions,
        ["2026-11"],
        Decimal("500"),
        None,
    )
    assert flow.income == Decimal("112000") and flow.net_savings == Decimal("42000")
    assert flow.savings_rate == Decimal("0.3750")
    assert flow.savings_rate_take_home_only == Decimal("0.3000")
    assert flow.unknown_contribution_months == ["2026-11"] and flow.month_to_date
