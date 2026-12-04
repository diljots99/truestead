"""Worked return figures (T077) and metal values (T085) from the specification."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from fractions import Fraction

import pytest

from pfm.investments.domain import metals
from pfm.investments.domain import returns as rets
from pfm.investments.domain.cashflows import CashFlow
from tests.oracles import xirr_oracle

D = dt.date
dec = Decimal


def test_xirr_of_a_24_instalment_sip_matches_the_oracle():
    flows = [CashFlow(D(2022 + (i // 12), 1 + i % 12, 5), dec("-1000")) for i in range(24)]
    flows.append(CashFlow(D(2024, 2, 5), dec("26500")))
    got = rets.xirr(flows).rate
    want = xirr_oracle.xirr([(f.on, Fraction(f.amount)) for f in flows])
    assert got is not None and want is not None and abs(float(got) - want) < 1e-9


def test_cagr_over_1095_days_is_about_11_87_percent():
    rate = rets.cagr(dec("100"), dec("140"), D(2021, 1, 1), D(2021, 1, 1) + dt.timedelta(days=1095))
    assert rate.rate is not None
    assert abs(rate.rate - dec("0.1187")) < dec("0.0001")


def test_absolute_return_and_unknown_when_nothing_was_put_in():
    assert rets.absolute_return(dec("110"), dec("10"), dec("100")).rate == dec("0.2")
    assert rets.absolute_return(dec("1"), dec("0"), dec("0")).rate is None


def test_no_sign_change_gives_unknown_with_a_reason():
    result = rets.xirr([CashFlow(D(2024, 1, 1), dec("100")), CashFlow(D(2024, 6, 1), dec("5"))])
    assert result.rate is None and result.reason


def test_forty_grams_of_22k_at_the_day_rate():
    value = metals.metal_value(dec("40"), "22K", {"22K": dec("7150.00")})
    assert value.amount == dec("286000.00")


def test_unknown_purity_gives_no_value_and_a_pledged_item_cannot_be_sold():
    assert metals.metal_value(dec("40"), "unknown", {"22K": dec("7150")}).amount is None
    with pytest.raises(metals.PledgeError):
        metals.guard_sale(True)
