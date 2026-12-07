from __future__ import annotations

import dataclasses
import datetime as dt
from decimal import Decimal

import pytest

from pfm.optimizer.domain import diff, engine
from pfm.optimizer.domain.model import (
    AssetHolding,
    EvaluationRequest,
    canonical,
    inputs_hash,
)
from pfm.optimizer.domain.opportunity import weighted_default
from pfm.optimizer.infrastructure.adapters.loan_simulator import LoanSimulator
from tests.unit.optimizer.fakes import checked_forecast, make_loan, snapshot

D = Decimal


def test_weighted_default_after_tax_by_where_money_sits() -> None:
    held = (AssetHolding("equity", D(300000), D("0.12")), AssetHolding("fd", D(100000), D("0.07")))
    assert weighted_default(held, D("0.30")) == D("0.075250")
    assert weighted_default(held, None) is None
    assert weighted_default((), D("0.3")) is None
    assert weighted_default((AssetHolding("x", D(10), None),), D("0.3")) is None


def test_canonical_is_strings_and_refuses_floats() -> None:
    assert canonical({"b": D("1.50"), "a": dt.date(2026, 1, 2), "c": (1, None, True)}) == {
        "a": "2026-01-02",
        "b": "1.50",
        "c": [1, None, True],
    }
    with pytest.raises(TypeError):
        canonical(1.5)


def test_inputs_hash_ignores_loan_order_and_changes_with_inputs() -> None:
    s = snapshot()
    req = EvaluationRequest(amount=D("1000"))
    flipped = dataclasses.replace(s, loans=tuple(reversed(s.loans)))
    assert inputs_hash(s, req) == inputs_hash(flipped, req)
    assert len(inputs_hash(s, req)) == 64
    assert inputs_hash(s, req) != inputs_hash(s, EvaluationRequest(amount=D("1001")))


def test_diff_lists_changed_inputs() -> None:
    old = snapshot()
    paid = dataclasses.replace(
        old.loans[1],
        outstanding_principal=D("250000"),
        nominal_rate=D("0.12"),
        emi=D(1),
        remaining_months=10,
        data_status="stale",
    )
    new = dataclasses.replace(
        old,
        loans=(old.loans[0], paid, old.loans[3], make_loan("e-new", "1000", "10", 12)),
        liquidity=dataclasses.replace(
            old.liquidity, available_now=D("1"), accessible_with_notice=D("2")
        ),
        emergency=dataclasses.replace(old.emergency, amount=D("3")),
        dues=dataclasses.replace(old.dues, amount=D("4")),
        tax=dataclasses.replace(old.tax, persons=()),
    )
    fields = {(c.field, c.loan_id) for c in diff.changed_inputs(old, new)}
    assert ("outstanding_principal", "b-personal") in fields
    assert {
        ("nominal_rate", "b-personal"),
        ("emi", "b-personal"),
        ("remaining_months", "b-personal"),
        ("data_status", "b-personal"),
    } <= fields
    assert ("loan", "c-card") in fields and ("loan", "e-new") in fields
    assert {"available_now", "accessible_with_notice", "emergency_target", "dues_30d", "tax"} <= {
        f for f, _ in fields
    }
    assert diff.changed_inputs(old, old) == ()
    gone = next(
        c for c in diff.changed_inputs(old, new) if c.field == "loan" and c.loan_id == "c-card"
    )
    assert gone.now is None and gone.was is not None
    row = diff.changed_inputs(
        old, dataclasses.replace(old, dues=dataclasses.replace(old.dues, amount=None))
    )[0]
    assert row.now is None


def test_unknown_inputs_flag_and_notice_tradeoff() -> None:
    sim = LoanSimulator()
    r = engine.evaluate(snapshot(dues=None), EvaluationRequest(amount=D("1000")), sim)
    assert "unknown_inputs" in r.flags
    s = snapshot(
        available="500000",
        notice="400000",
        forecast=checked_forecast((dt.date(2026, 12, 3), "900000", "0")),
    )
    s = dataclasses.replace(s, liquidity=dataclasses.replace(s.liquidity, notice_days=30))
    r2 = engine.evaluate(s, EvaluationRequest(amount=D("100000")), sim)
    assert any("30 days' notice" in t for t in r2.trade_offs)


def test_lost_tax_benefit_is_a_trade_off() -> None:
    r = engine.evaluate(snapshot(), EvaluationRequest(amount=D("200000")), LoanSimulator())
    assert any("deduct" in t for t in r.trade_offs)


def test_monthly_extra_closing_loans_carries_leftover_to_the_next() -> None:
    loans = (make_loan("s", "100000", "12", 24), make_loan("l", "600000", "10", 60))
    sim = LoanSimulator()
    big = engine.evaluate(
        snapshot(loans), EvaluationRequest(mode="monthly_extra", monthly_extra=D("60000")), sim
    )
    snow = next(s for s in big.strategies if s.id == "snowball")
    assert snow.allocations[0].closes_loan and snow.allocations[0].loan_id == "s"
    assert snow.totals.loans_closed
    assert len(snow.allocations) == 2
    tiny = engine.evaluate(
        snapshot(loans), EvaluationRequest(mode="monthly_extra", monthly_extra=D("100")), sim
    )
    assert next(s for s in tiny.strategies if s.id == "snowball").totals.interest_saved > 0
