"""T008: snapshots, requests and results survive canonical JSON unchanged, money is never a JSON
number, and equal inputs give byte-identical output."""

from __future__ import annotations

import json
from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from pfm.optimizer.domain import engine
from pfm.optimizer.domain.model import (
    EvaluationRequest,
    InputSnapshot,
    canonical,
    canonical_json,
    inputs_hash,
    restore,
)
from tests.unit.optimizer import fakes as f

pytestmark = pytest.mark.property
SIM = f.LoanSimulator()
amounts = st.integers(min_value=1000, max_value=900000).map(Decimal)


@settings(max_examples=25, deadline=None)
@given(amount=amounts)
def test_round_trip_and_byte_identity(amount: Decimal) -> None:
    snap = f.snapshot()
    request = EvaluationRequest(mode="lump_sum", amount=amount)
    result = engine.evaluate(snap, request, SIM)
    assert restore(InputSnapshot, json.loads(canonical_json(snap))) == snap
    assert restore(EvaluationRequest, json.loads(canonical_json(request))) == request
    assert canonical_json(result) == canonical_json(engine.evaluate(snap, request, SIM))
    assert inputs_hash(snap, request) == inputs_hash(f.snapshot(), request)


def walk(node: object, path: str = "") -> list[str]:
    """Paths of every float in a canonical document: there must be none."""
    if isinstance(node, float):
        return [path]
    if isinstance(node, dict):
        return [p for k, v in node.items() for p in walk(v, f"{path}.{k}")]
    if isinstance(node, list):
        return [p for i, v in enumerate(node) for p in walk(v, f"{path}[{i}]")]
    return []


@settings(max_examples=10, deadline=None)
@given(amount=amounts)
def test_no_float_anywhere(amount: Decimal) -> None:
    request = EvaluationRequest(mode="lump_sum", amount=amount)
    snap = f.snapshot()
    assert walk(canonical(engine.evaluate(snap, request, SIM))) == []
    assert walk(canonical(snap)) == []
