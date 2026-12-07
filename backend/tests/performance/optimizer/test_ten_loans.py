"""T053: ten loans stay inside the time budgets (plan: capacity and costs 300 ms, a full
evaluation 1.5 s). The limits carry a margin over a measured run so a slow CI machine does not
make this flaky; a real slowdown (an accidental quadratic step) still fails."""

from __future__ import annotations

import time
from decimal import Decimal

import pytest

from pfm.optimizer.domain import capacity as cap
from pfm.optimizer.domain import engine
from pfm.optimizer.domain.model import EvaluationRequest
from tests.unit.optimizer import fakes as f

pytestmark = pytest.mark.performance
MARGIN = 1


def ten() -> tuple[object, ...]:
    return tuple(
        f.make_loan(
            f"loan-{n:02d}",
            str(100000 + 40000 * n),
            str(8 + n),
            24 + 12 * n,
            charge_pct="2" if n % 3 == 0 else None,
        )
        for n in range(10)
    )


def test_capacity_and_costs_under_300_ms() -> None:
    snap = f.snapshot(ten())  # type: ignore[arg-type]
    started = time.perf_counter()
    cap.capacity(snap, Decimal(100000))
    engine.cost_profiles(snap, f.LoanSimulator(), None)
    assert time.perf_counter() - started < 0.3 * MARGIN


def test_a_full_evaluation_under_1_5_s() -> None:
    snap = f.snapshot(ten())  # type: ignore[arg-type]
    request = EvaluationRequest(mode="lump_sum", amount=Decimal(300000))
    started = time.perf_counter()
    result = engine.evaluate(snap, request, f.LoanSimulator())
    elapsed = time.perf_counter() - started
    assert result.strategies
    assert elapsed < 1.5 * MARGIN, elapsed
    print(f"ten loans: {elapsed:.2f}s")
