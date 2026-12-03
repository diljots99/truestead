"""Unit tests for the pure investments domain: replay, returns, gates, dedup, allocation, fx,
retirement, SIPs and metals. No database."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from fractions import Fraction

import pytest

from pfm.investments.domain import allocation, dedup, fx, gates, metals, retirement, sip
from pfm.investments.domain import returns as rets
from pfm.investments.domain.cashflows import CashFlow
from pfm.investments.domain.replay import NegativeUnits, ReplayError, Txn, replay
from tests.oracles import xirr_oracle

D = dt.date
dec = Decimal


def txn(type_: str, day: dt.date, qty: str | None = None, net: str | None = None, **kw) -> Txn:
    return Txn(
        id=kw.pop("id", uuid.uuid4()),
        type=type_,
        trade_date=day,
        quantity=dec(qty) if qty else None,
        net_amount=dec(net) if net else None,
        **kw,
    )


# --------------------------------------------------------------------------- replay


def test_fifo_takes_the_oldest_lot_first():
    rows = [
        txn("purchase", D(2024, 1, 1), "10", "1000"),
        txn("purchase", D(2024, 2, 1), "10", "2000"),
        txn("sale", D(2024, 3, 1), "15", "3000"),
    ]
    position = replay(rows)
    assert position.quantity == dec("5")
    assert position.cost == dec("1000.0000")
    assert sum((a.cost for a in position.allocations), dec(0)) == dec("2000.0000")


def test_bonus_lot_has_zero_cost_and_split_keeps_total_cost():
    position = replay(
        [
            txn("purchase", D(2024, 1, 1), "10", "1000"),
            txn("bonus", D(2024, 2, 1), "5"),
            txn("split", D(2024, 3, 1), ratio_num=2, ratio_den=1),
        ]
    )
    assert position.quantity == dec("30")
    assert position.cost == dec("1000.0000")


def test_selling_more_than_held_is_refused():
    with pytest.raises(NegativeUnits):
        replay([txn("purchase", D(2024, 1, 1), "1", "10"), txn("sale", D(2024, 2, 1), "2", "30")])


def test_a_purchase_needs_a_quantity():
    with pytest.raises(ReplayError):
        replay([txn("purchase", D(2024, 1, 1), None, "10")])


def test_reversal_cancels_its_target():
    bought = txn("purchase", D(2024, 1, 1), "10", "1000")
    undo = txn("reversal", D(2024, 1, 2), reverses_id=bought.id)
    assert replay([bought, undo]).quantity == dec(0)


def test_capital_repayment_lowers_cost_not_units():
    position = replay(
        [
            txn("purchase", D(2024, 1, 1), "10", "1000"),
            txn("distribution_capital_repayment", D(2024, 6, 1), None, "100"),
        ]
    )
    assert position.quantity == dec("10")
    assert position.cost == dec("900.0000")


# --------------------------------------------------------------------------- returns


def test_xirr_matches_the_exact_oracle():
    flows = [
        CashFlow(D(2023, 1, 1), dec("-1000")),
        CashFlow(D(2023, 7, 1), dec("-500")),
        CashFlow(D(2024, 6, 1), dec("1800")),
    ]
    got = rets.xirr(flows).rate
    want = xirr_oracle.xirr([(f.on, Fraction(f.amount)) for f in flows])
    assert got is not None and want is not None
    assert abs(float(got) - want) < 1e-9


def test_xirr_is_unknown_without_a_sign_change():
    result = rets.xirr([CashFlow(D(2024, 1, 1), dec("-100")), CashFlow(D(2024, 6, 1), dec("-5"))])
    assert result.rate is None and result.reason


def test_cagr_and_absolute_return():
    assert rets.cagr(dec("100"), dec("121"), D(2022, 1, 1), D(2024, 1, 1)).rate is not None
    assert rets.cagr(dec("0"), dec("1"), D(2022, 1, 1), D(2024, 1, 1)).rate is None
    assert rets.absolute_return(dec("120"), dec("0"), dec("100")).rate == dec("0.2")
    assert rets.absolute_return(dec("1"), dec("0"), dec("0")).rate is None


# --------------------------------------------------------------------------- gates


def test_unit_gate_passes_and_fails_at_the_registrar_decimals():
    ok = gates.unit_gate(dec("10"), dec("5"), dec("3"), dec("12.0004"), 3)
    assert ok.passed
    bad = gates.unit_gate(dec("10"), dec("5"), dec("3"), dec("12.5"), 3)
    assert not bad.passed and bad.difference == dec("0.500")


def test_money_gate_to_the_paisa():
    assert gates.money_gate(dec("100"), dec("50"), dec("5"), dec("10"), dec("145")).passed
    assert not gates.money_gate(dec("100"), dec("50"), dec("5"), dec("10"), dec("146")).passed


# --------------------------------------------------------------------------- dedup


def test_natural_key_is_stable_and_partition_splits_new_and_seen():
    key = dedup.natural_key("F1", D(2024, 1, 1), "purchase", dec("1.5"), dec("100"), "ref")
    assert key == dedup.natural_key(
        "F1", D(2024, 1, 1), "purchase", dec("1.500"), dec("100.00"), "ref"
    )
    incoming = [
        dedup.Incoming(key, "F1", D(2024, 1, 1), "purchase", dec("1.5")),
        dedup.Incoming("other", "F1", D(2024, 1, 2), "purchase", dec("2")),
    ]
    result = dedup.partition(incoming, {key}, set())
    assert [i.key for i in result.new] == ["other"]
    assert [i.key for i in result.already_recorded] == [key]


# --------------------------------------------------------------------------- allocation


def test_percentages_sum_to_exactly_one_hundred():
    pct = allocation.percentages({"equity": dec("1"), "debt": dec("1"), "gold": dec("1")})
    assert sum(pct.values()) == dec("100.00")


def test_drift_and_split_validation():
    rows = allocation.drift(
        {"equity": dec("700"), "debt": dec("300")},
        {"equity": dec("60"), "debt": dec("40")},
        dec("1000"),
    )
    assert {r.asset_class for r in rows} == {"equity", "debt"}
    allocation.validate_split({"equity": dec("65"), "debt": dec("35")})
    with pytest.raises(ValueError):
        allocation.validate_split({"equity": dec("60"), "debt": dec("20")})


# --------------------------------------------------------------------------- fx


def test_fx_split_attributes_price_and_currency_effects():
    result = fx.split_gain(dec("100"), dec("120"), dec("80"), dec("85"))
    assert result is not None
    assert result.cost_inr == dec("8000.0000") and result.value_inr == dec("10200.0000")
    assert result.price_effect_inr + result.currency_effect_inr == result.gain_inr
    assert fx.split_gain(dec("1"), dec("1"), None, dec("85")) is None


def test_foreign_flag():
    assert fx.is_foreign("USD", "NASDAQ")
    assert not fx.is_foreign("INR", "NSE")
    assert not fx.is_foreign("USD", "NSE")


# --------------------------------------------------------------------------- retirement


def test_ppf_maturity_is_fifteen_financial_years_after_opening():
    assert retirement.ppf_maturity(D(2015, 4, 1)) == D(2031, 3, 31)
    assert retirement.financial_year_start(D(2024, 3, 31)) == D(2023, 4, 1)
    assert retirement.financial_year_start(D(2024, 4, 1)) == D(2024, 4, 1)


def test_retirement_summary_keeps_the_projection_apart():
    out = retirement.summarise(
        dec("1000"),
        D(2024, 3, 31),
        [("employee", D(2024, 5, 1), dec("10")), ("interest", D(2024, 6, 1), dec("2"))],
        D(2024, 7, 1),
        None,
        dec("50"),
    )
    assert out.balance == dec("1000") and out.projection == dec("1050")


# --------------------------------------------------------------------------- sip


def test_sip_detection_needs_a_monthly_run():
    found = sip.detect([(D(2024, m, 5), dec("1000")) for m in (1, 2, 3, 4)])
    assert found is not None and found.day_of_month == 5 and found.instalments == 4
    assert sip.detect([(D(2024, 1, 5), dec("1000"))]) is None


def test_sip_state_machine():
    assert sip.transition("active", "paused") == "paused"
    with pytest.raises(sip.SipStateError):
        sip.transition("stopped", "active")


# --------------------------------------------------------------------------- metals


def test_metal_value_by_purity_and_unknown():
    rates = {"24K": dec("7000"), "22K": dec("6500")}
    assert metals.metal_value(dec("10"), "22K", rates).amount == dec("65000")
    assert metals.metal_value(dec("10"), "18K", rates).from_factor
    assert metals.metal_value(dec("10"), "unknown", rates).amount is None
    assert metals.metal_value(dec("10"), "other", rates, 900).amount == dec("63000")
    assert metals.metal_value(dec("10"), "22K", {}).amount is None


def test_pledged_item_cannot_be_sold():
    with pytest.raises(metals.PledgeError):
        metals.guard_sale(True)
    metals.guard_sale(False)
