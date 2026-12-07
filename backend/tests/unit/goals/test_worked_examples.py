"""The spec's hand-computed projection examples (quickstart scenario 7)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal as D

from pfm.goals.domain import projection, required

DAY = dt.date(2026, 11, 30)
NOTHING = [projection.SimSource(D(0), D(0))]


def test_forty_thousand_a_month_for_twelve_months() -> None:
    assert required.required_contribution(NOTHING, D("480000"), 12, D(0)) == D("40000.00")


def test_thirty_thousand_a_month_arrives_in_month_16() -> None:
    result = projection.simulate(NOTHING, D("30000"), D("480000"), DAY, growth=False)
    assert result.months == 16


def test_emergency_fund_at_twenty_thousand_arrives_in_month_23() -> None:
    result = projection.simulate(NOTHING, D("20000"), D("440690"), DAY, growth=False)
    assert result.months == 23
