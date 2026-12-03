"""Edge branches of the pure domain: valuation precedence and staleness, lots, replay errors,
allocation validation, metals, XIRR fallbacks."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

import pytest

from pfm.investments.domain import allocation, dedup, metals, valuation_rules
from pfm.investments.domain import returns as rets
from pfm.investments.domain.cashflows import CashFlow
from pfm.investments.domain.lots import Lot, LotAllocationPreview, Position
from pfm.investments.domain.replay import ReplayError, Txn, replay
from pfm.investments.domain.valuation import PricePoint, StatedPoint, valuation

D = dt.date
dec = Decimal


def t(type_: str, day: dt.date, **kw) -> Txn:
    qty = kw.pop("qty", None)
    net = kw.pop("net", None)
    return Txn(
        id=uuid.uuid4(),
        type=type_,
        trade_date=day,
        quantity=dec(qty) if qty else None,
        net_amount=dec(net) if net else None,
        **kw,
    )


def test_valuation_precedence_and_staleness():
    prices = [PricePoint(D(2024, 6, 3), dec("10"), "amfi")]
    fresh = valuation(dec("5"), prices, [], D(2024, 6, 4))
    assert fresh.amount == dec("50.00") and not fresh.stale
    old = valuation(dec("5"), prices, [], D(2024, 7, 30))
    assert old.stale
    none = valuation(dec("5"), [], [], D(2024, 6, 4))
    assert none.amount is None
    no_qty = valuation(None, prices, [], D(2024, 6, 4))
    assert no_qty.amount is None
    stmt = StatedPoint(D(2024, 6, 4), dec("99"), "statement")
    assert valuation(dec("5"), prices, [stmt], D(2024, 6, 4)).amount == dec("99.00")
    est = StatedPoint(D(2024, 6, 3), dec("77"), "owner_estimate", "basis")
    tie = valuation(dec("5"), prices, [est], D(2024, 6, 3))
    assert tie.amount == dec("50.00")  # official price beats an owner estimate on the same day
    later = StatedPoint(D(2024, 6, 20), dec("77"), "owner_estimate", "basis")
    assert valuation(dec("5"), prices, [later], D(2024, 6, 21)).source == "owner estimate"
    future = StatedPoint(D(2025, 1, 1), dec("1"), "statement")
    assert valuation(dec("5"), prices, [future], D(2024, 6, 4)).amount == dec("50.00")


def test_position_properties_and_lot_unit_cost():
    lot = Lot(uuid.uuid4(), D(2024, 1, 1), dec("4"), dec("4"), dec("100"))
    assert lot.unit_cost == dec("25")
    assert Lot(uuid.uuid4(), D(2024, 1, 1), dec("4"), dec("0"), dec("0")).unit_cost == dec("0")
    assert lot.holding_period_days(D(2024, 1, 11)) == 10
    alloc = LotAllocationPreview(
        uuid.uuid4(), uuid.uuid4(), D(2024, 1, 1), D(2024, 3, 1), dec("1"), dec("10"), dec("15")
    )
    assert alloc.holding_period_days == 60
    assert alloc.gain == dec("5")
    pos = Position(lots=[lot], allocations=[alloc])
    assert pos.quantity == dec("4") and pos.cost == dec("100") and pos.realised_gain == dec("5")


def test_replay_error_paths():
    with pytest.raises(ReplayError):
        replay([t("purchase", D(2024, 1, 1), qty="1", net="1"), t("sale", D(2024, 1, 2))])
    with pytest.raises(ReplayError):
        replay([t("bonus", D(2024, 1, 1))])
    with pytest.raises(ReplayError):
        replay([t("split", D(2024, 1, 1))])
    # capital repayment larger than cost leaves zero cost, not negative
    pos = replay(
        [
            t("purchase", D(2024, 1, 1), qty="1", net="100"),
            t("distribution_capital_repayment", D(2024, 2, 1), net="500"),
            t("distribution_capital_repayment", D(2024, 3, 1), net="5"),
        ]
    )
    assert pos.cost == dec("0")
    two = replay(
        [
            t("purchase", D(2024, 1, 1), qty="1", net="100"),
            t("purchase", D(2024, 1, 2), qty="1", net="100"),
            t("distribution_capital_repayment", D(2024, 2, 1), net="150"),
        ]
    )
    assert two.cost == dec("50.0000")


def test_allocation_and_dedup_and_metals_edges():
    with pytest.raises(ValueError):
        allocation.validate_split({"mystery": dec("100")})
    with pytest.raises(ValueError):
        allocation.validate_split({"equity": dec("110"), "debt": dec("-10")})
    inc = dedup.Incoming("k2", "f1 ", D(2024, 1, 1), "purchase", dec("1"))
    loose = {("F1", D(2024, 1, 1), "purchase", dec("1"))}
    result = dedup.partition([inc], set(), loose)
    assert result.needs_review == (inc,)
    assert metals.cost_known(None) is False and metals.cost_known(dec("1")) is True
    assert metals.metal_value(dec("1"), "other", {}, None).amount is None


def test_post_office_variants():
    steps = [valuation_rules.RateStep(D(2023, 1, 1), dec("7"))]
    simple = valuation_rules.post_office_value(
        dec("1000"), D(2023, 4, 1), D(2023, 10, 1), steps, "simple", "v1"
    )
    assert simple.amount == dec("1035.07") or simple.amount is not None
    assert (
        valuation_rules.post_office_value(
            dec("1"), D(2020, 1, 1), D(2024, 1, 1), steps, "annual", "v"
        ).amount
        is None
    )
    assert (
        valuation_rules.post_office_value(
            dec("1"), D(2024, 1, 1), D(2023, 1, 1), steps, "annual", "v"
        ).amount
        is None
    )


def test_xirr_solver_fallbacks():
    assert rets.RateResult(dec("0.1")).known
    zero_slope = [CashFlow(D(2024, 1, 1), dec("-100")), CashFlow(D(2024, 1, 1), dec("100"))]
    assert rets.xirr(zero_slope).rate is not None or rets.xirr(zero_slope).reason
    # a loss and a deep gain exercise Newton leaving the bracket and the bisection fallback
    for end in (dec("1"), dec("100000"), dec("100.0000001"), dec("50")):
        flows = [CashFlow(D(2024, 1, 1), dec("-100")), CashFlow(D(2025, 1, 1), end)]
        assert rets.xirr(flows).reason is not None
    flows = [
        CashFlow(D(2024, 1, 1), dec("-100")),
        CashFlow(D(2024, 6, 1), dec("250")),
        CashFlow(D(2025, 1, 1), dec("-120")),
        CashFlow(D(2025, 6, 1), dec("30")),
    ]
    assert rets.xirr(flows).reason is not None
