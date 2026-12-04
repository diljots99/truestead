"""T046: allocations and the unallocated rest equal the amount, nothing exceeds a loan's closing
amount, and the result does not depend on the order loans are listed in."""

from __future__ import annotations

from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from pfm.optimizer.domain import engine
from pfm.optimizer.domain.model import EvaluationRequest, canonical_json
from tests.unit.optimizer import fakes as f

pytestmark = pytest.mark.property
SIM = f.LoanSimulator()


@settings(max_examples=25, deadline=None)
@given(amount=st.integers(min_value=1000, max_value=3_000_000))
def test_every_strategy_accounts_for_the_whole_amount(amount: int) -> None:
    snap = f.snapshot()
    result = engine.evaluate(snap, EvaluationRequest(mode="lump_sum", amount=Decimal(amount)), SIM)
    closing = {c.loan_id: c.closing_amount for c in result.loan_costs}
    for strategy in result.strategies:
        total = sum((a.amount for a in strategy.allocations), start=Decimal(0))
        assert total + strategy.unallocated == Decimal(amount), strategy.id
        assert strategy.unallocated >= 0
        for a in strategy.allocations:
            assert a.amount <= closing[a.loan_id], (strategy.id, a.loan_id)


@settings(max_examples=10, deadline=None)
@given(amount=st.integers(min_value=1000, max_value=900_000), data=st.data())
def test_loan_order_does_not_change_the_result(amount: int, data: st.DataObject) -> None:
    loans = list(f.household_loans())
    shuffled = data.draw(st.permutations(loans))
    request = EvaluationRequest(mode="lump_sum", amount=Decimal(amount))
    a = engine.evaluate(f.snapshot(loans), request, SIM)
    b = engine.evaluate(f.snapshot(shuffled), request, SIM)
    assert canonical_json(a.strategies) == canonical_json(b.strategies)


@settings(max_examples=10, deadline=None)
@given(amount=st.integers(min_value=1000, max_value=900_000))
def test_a_single_prepayment_matches_the_simulator(amount: int) -> None:
    """Parity with F05's simulator (SC-002): the avalanche allocation's saving is the
    simulator's own figure for that loan, amount and option, before the tax effect."""
    snap = f.snapshot()
    request = EvaluationRequest(mode="lump_sum", amount=Decimal(amount))
    result = engine.evaluate(snap, request, SIM)
    by_id = {ln.loan_id: ln for ln in snap.loans}
    for allocation in next(s for s in result.strategies if s.id == "avalanche").allocations:
        loan = by_id[allocation.loan_id]
        direct = SIM.simulate(
            loan.simulator_state,
            [(snap.as_of, allocation.amount)],
            "tenure" if allocation.option != "reduce_emi" else "emi",
        )
        if allocation.charge == 0:  # the saving shown is net of the lost deduction
            gross = allocation.interest_saved - allocation.tax_effect
            assert abs(gross - direct.interest_saved) <= Decimal("0.01")
