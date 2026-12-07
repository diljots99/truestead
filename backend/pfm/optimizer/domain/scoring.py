"""Objectives, normalisation, rank-to-weight and the proposal (research R8).

Five objectives from the same simulation. Raw values are shown as they are; for the proposal each
is min-max normalised over the candidate set (1 = best, all-equal gives 1). The owner's ranking
becomes rank-order-centroid weights, or the owner enters weights that sum to 1.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
from collections.abc import Sequence
from decimal import Decimal

from pfm.optimizer.domain.model import (
    OBJECTIVES,
    ONE,
    ZERO,
    EvaluationRequest,
    GivesUp,
    InvalidRequest,
    Proposal,
    StrategyResult,
    q2,
    q6,
)

OBJECTIVE_TEXT = {
    "interest_saved": "interest saved",
    "emi_freed": "monthly EMI freed",
    "loans_closed": "loans closed",
    "debt_free_date": "debt-free date",
    "liquidity_kept": "cash kept in reserve",
}


def inr(value: Decimal) -> str:
    """₹1,23,450.00 with Indian digit grouping."""
    sign = "-" if value < 0 else ""
    whole, frac = format(abs(q2(value)), "f").split(".")
    head, tail = whole[:-3], whole[-3:]
    groups: list[str] = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return f"{sign}₹{','.join([*groups, tail])}.{frac}"


def centroid_weights(ranking: Sequence[str]) -> dict[str, Decimal]:
    """Rank-order centroid: w_i = (1/n) x sum over k from i to n of 1/k (Q10)."""
    n = len(ranking)
    weights = [q6(sum((ONE / k for k in range(i, n + 1)), start=ZERO) / n) for i in range(1, n + 1)]
    weights[0] += ONE - sum(weights, start=ZERO)  # rounding remainder goes to the top rank
    return dict(zip(ranking, weights, strict=True))


def weights_for(request: EvaluationRequest) -> dict[str, Decimal]:
    if request.objective_weights:
        given = dict(request.objective_weights)
        if set(given) != set(OBJECTIVES):
            raise InvalidRequest("Give a weight for each of the five objectives.")
        if any(w < 0 for w in given.values()) or sum(given.values(), start=ZERO) != ONE:
            raise InvalidRequest("The weights must be zero or more and add up to 100%.")
        return given
    ranking = tuple(request.objective_ranking)
    if sorted(ranking) != sorted(OBJECTIVES):
        raise InvalidRequest("Rank each of the five objectives exactly once.")
    return centroid_weights(ranking)


def raw(s: StrategyResult, objective: str) -> Decimal:
    """Raw objective value where higher is better (the debt-free date as days, negated)."""
    t = s.totals
    if objective == "interest_saved":
        return t.interest_saved
    if objective == "emi_freed":
        return t.emi_freed_monthly
    if objective == "loans_closed":
        return Decimal(len(t.loans_closed))
    if objective == "liquidity_kept":
        return t.liquidity_kept
    return Decimal(-(t.debt_free_date or dt.date.max).toordinal())


def score(
    strategies: Sequence[StrategyResult], weights: dict[str, Decimal]
) -> list[StrategyResult]:
    """Fill `normalised` and `weighted_score` on every strategy."""
    spans: dict[str, tuple[Decimal, Decimal]] = {}
    for o in OBJECTIVES:
        values = [raw(s, o) for s in strategies]
        spans[o] = (min(values), max(values))
    scored = []
    for s in strategies:
        norm = {}
        for o in OBJECTIVES:
            low, high = spans[o]
            norm[o] = ONE if high == low else q6((raw(s, o) - low) / (high - low))
        total = q6(sum((norm[o] * weights[o] for o in OBJECTIVES), start=ZERO))
        scored.append(
            dataclasses.replace(
                s, normalised=tuple((o, norm[o]) for o in OBJECTIVES), weighted_score=total
            )
        )
    return scored


def _tie_key(s: StrategyResult) -> tuple[Decimal, Decimal, Decimal, int, str]:
    return (
        -s.weighted_score,
        -s.totals.interest_saved,
        Decimal((s.totals.debt_free_date or dt.date.max).toordinal()),
        len(s.allocations),
        s.id,
    )


def best_by_objective(strategies: Sequence[StrategyResult]) -> dict[str, str]:
    return {
        o: min(strategies, key=lambda s: (-raw(s, o), -s.totals.interest_saved, s.id)).id
        for o in OBJECTIVES
    }


def _gap(objective: str, best: StrategyResult, chosen: StrategyResult) -> str:
    a, b = best.totals, chosen.totals
    if objective == "interest_saved":
        return f"{inr(a.interest_saved - b.interest_saved)} less interest saved"
    if objective == "emi_freed":
        return f"{inr(a.emi_freed_monthly - b.emi_freed_monthly)} less EMI freed each month"
    if objective == "loans_closed":
        return f"{len(a.loans_closed) - len(b.loans_closed)} fewer loans closed"
    if objective == "liquidity_kept":
        return f"{inr(a.liquidity_kept - b.liquidity_kept)} less cash kept"
    late = (b.debt_free_date or dt.date.max) - (a.debt_free_date or dt.date.max)
    return f"debt-free {late.days} days later"


def propose(
    strategies: Sequence[StrategyResult], ranking: Sequence[str]
) -> tuple[Proposal, dict[str, str]]:
    """The best weighted strategy, why, and what it gives up against the best of each objective."""
    chosen = min(strategies, key=_tie_key)
    best = best_by_objective(strategies)
    by_id = {s.id: s for s in strategies}
    gives_up = tuple(
        GivesUp(o, best[o], _gap(o, by_id[best[o]], chosen))
        for o in OBJECTIVES
        if raw(by_id[best[o]], o) > raw(chosen, o)
    )
    top = ranking[0] if ranking else OBJECTIVES[0]
    why = (
        f"Best fit for your priorities, led by {OBJECTIVE_TEXT[top]}.",
        f"Saves {inr(chosen.totals.interest_saved)} of interest after tax and charges.",
    )
    return Proposal(chosen.id, why, gives_up), best
