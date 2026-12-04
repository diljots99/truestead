"""T069: a monthly extra on the sample household (quickstart scenario 17)."""

from __future__ import annotations

import time
from decimal import Decimal

from pfm.optimizer.domain import engine
from pfm.optimizer.domain.model import EvaluationRequest
from pfm.optimizer.infrastructure.adapters.loan_simulator import LoanSimulator
from tests.acceptance.optimizer.golden import household

D = Decimal
BUDGET_SECONDS = 20  # set from a measured run of about 2 s for six loans, with headroom for CI


def test_a_monthly_extra_is_spread_and_rolls_over() -> None:
    request = EvaluationRequest(mode="monthly_extra", monthly_extra=D("20000"))
    started = time.perf_counter()
    result = engine.evaluate(household(), request, LoanSimulator())
    assert time.perf_counter() - started < BUDGET_SECONDS
    assert result.strategies
    for strategy in result.strategies:
        assert all(a.amount >= 0 for a in strategy.allocations)
        assert strategy.totals.interest_saved >= 0
    assert result.assumptions and result.disclaimer


def test_rollover_off_never_saves_more_than_rollover_on() -> None:
    on = engine.evaluate(
        household(),
        EvaluationRequest(mode="monthly_extra", monthly_extra=D("20000"), rollover=True),
        LoanSimulator(),
    )
    off = engine.evaluate(
        household(),
        EvaluationRequest(mode="monthly_extra", monthly_extra=D("20000"), rollover=False),
        LoanSimulator(),
    )
    best_on = max(s.totals.interest_saved for s in on.strategies)
    best_off = max(s.totals.interest_saved for s in off.strategies)
    assert best_on >= best_off
