"""T053: the sample household gives the hand-worked figures and a stable, explained proposal
(SC-001, SC-002)."""

from __future__ import annotations

from decimal import Decimal

from pfm.optimizer.domain import engine
from pfm.optimizer.domain.model import DEFAULT_RANKING, EvaluationRequest, canonical
from pfm.optimizer.infrastructure.adapters.loan_simulator import LoanSimulator
from tests.acceptance.optimizer.golden import expected, household

D = Decimal
SIM = LoanSimulator()


def run(**kw: object) -> object:
    request = EvaluationRequest(mode="lump_sum", amount=D("200000"), **kw)  # type: ignore[arg-type]
    return engine.evaluate(household(), request, SIM)


def test_hand_worked_figures() -> None:
    want = expected()["hand"]
    result = run()
    assert format(result.capacity.capacity, "f") == want["capacity"]  # type: ignore[attr-defined]
    rates = {c.loan_id: c for c in result.loan_costs}  # type: ignore[attr-defined]
    for loan_id, rate in want["effective_rate"].items():
        assert rates[loan_id].effective_rate == D(rate)
    personal = rates["b-personal"]
    assert personal.charge.rate_on_amount == D(want["personal_loan_charge_with_gst"])


def test_pinned_regression_figures() -> None:
    want = expected()["regression"]
    result = run()
    by_id = {s.id: s for s in result.strategies}  # type: ignore[attr-defined]
    assert result.proposal.strategy_id == want["proposal"]  # type: ignore[attr-defined]
    assert len(result.strategies) == want["strategy_count"]  # type: ignore[attr-defined]
    avalanche = by_id["avalanche"]
    assert [a.loan_id for a in avalanche.allocations] == want["avalanche_order"]
    assert {a.loan_id: format(a.amount, "f") for a in avalanche.allocations} == want[
        "avalanche_allocations"
    ]
    got = {c.loan_id: format(c.net_saving_per_rupee, "f") for c in result.loan_costs}  # type: ignore[attr-defined]
    assert got == want["net_saving_per_rupee"]


def test_every_strategy_accounts_for_the_whole_amount() -> None:
    for strategy in run().strategies:  # type: ignore[attr-defined]
        total = sum((a.amount for a in strategy.allocations), start=D(0)) + strategy.unallocated
        assert total == D("200000"), strategy.id


def test_best_by_objective_is_marked_and_ranking_drives_the_proposal() -> None:
    result = run()
    best = dict(result.best_by_objective)  # type: ignore[attr-defined]
    assert set(best) == set(DEFAULT_RANKING)
    proposals = set()
    for objective in DEFAULT_RANKING:
        ranking = (objective, *[o for o in DEFAULT_RANKING if o != objective])
        proposals.add(run(objective_ranking=ranking).proposal.strategy_id)  # type: ignore[attr-defined]
    assert len(proposals) >= 2, "changing the ranking never changed the proposal"


def test_rerun_is_identical() -> None:
    assert canonical(run()) == canonical(run())
