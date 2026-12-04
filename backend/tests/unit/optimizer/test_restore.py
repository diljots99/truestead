from __future__ import annotations

import json
from decimal import Decimal

from pfm.optimizer.domain import engine
from pfm.optimizer.domain.model import (
    EvaluationRequest,
    InputSnapshot,
    Override,
    canonical,
    canonical_json,
    restore,
)
from pfm.optimizer.infrastructure.adapters.loan_simulator import LoanSimulator
from tests.unit.optimizer.fakes import checked_forecast, snapshot

D = Decimal


def test_snapshot_and_request_round_trip_through_canonical_json() -> None:
    import datetime as dt

    snap = snapshot(
        forecast=checked_forecast((dt.date(2026, 12, 10), "900000", "10"), surplus=["1", "2"]),
        alternative="0.05",
    )
    req = EvaluationRequest(
        amount=D("1000.50"),
        owner_order=("a",),
        allocation_override=(Override("a", D("5"), "reduce_emi"),),
        objective_weights=(("interest_saved", D(1)),),
    )
    s2 = restore(InputSnapshot, json.loads(canonical_json(snap)))
    r2 = restore(EvaluationRequest, json.loads(canonical_json(req)))
    assert s2 == snap and r2 == req


def test_no_json_number_carries_money() -> None:
    result = engine.evaluate(snapshot(), EvaluationRequest(amount=D("200000")), LoanSimulator())
    doc = canonical(result)

    def walk(v: object, key: str = "") -> None:
        if isinstance(v, dict):
            for k, x in v.items():
                walk(x, k)
        elif isinstance(v, list):
            for x in v:
                walk(x, key)
        else:
            assert not isinstance(v, float), key
            if isinstance(v, int) and not isinstance(v, bool):
                assert key in {
                    "remaining_months",
                    "notice_days",
                    "months",
                    "emi_day",
                    "tenure_months",
                } or key.endswith("_days"), key

    walk(doc)
    assert engine.cost_profiles(snapshot(), LoanSimulator(), D("0.05"))[0].alternative_default == D(
        "0.05"
    )
