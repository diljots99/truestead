"""`evaluate(snapshot, request, simulator) -> Result`: pure and deterministic (research R1, R12).

No clock, no I/O, no randomness. The simulator is F05's pure function behind a port, so the same
snapshot and request always give the same result, byte for byte once serialised.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
from collections.abc import Sequence
from decimal import Decimal

from pfm.optimizer.domain import capacity as cap
from pfm.optimizer.domain import cost, monthly, scoring, strategies
from pfm.optimizer.domain.model import (
    ENGINE_VERSION,
    OBJECTIVES,
    ONE,
    ZERO,
    Allocation,
    AlternativeReturn,
    Assumption,
    CapacityResult,
    EvaluationRequest,
    InputSnapshot,
    InvalidRequest,
    LoanCostProfile,
    Result,
    Simulator,
    StrategyResult,
    Totals,
    q2,
)
from pfm.optimizer.domain.scoring import inr
from pfm.optimizer.domain.strategies import Context

__all__ = ["ENGINE_VERSION", "alternative_of", "assumptions_for", "cost_profiles", "evaluate"]

ADJUSTED = "adjusted"


def default_amount(capacity: CapacityResult, profiles: Sequence[LoanCostProfile]) -> Decimal:
    """The largest principal whose cash needed (principal plus charge, Q2) fits the capacity.
    The charge is taken at the highest rate among eligible loans, which can only be too careful."""
    rates = [
        p.charge.rate_on_amount or ZERO for p in profiles if p.eligibility.status == "eligible"
    ]
    worst = max(rates, default=ZERO)
    return q2(capacity.capacity / (ONE + worst))


def totals_of(
    ctx: Context,
    allocations: Sequence[Allocation],
    finals: dict[str, dt.date | None],
    liquidity_bound: Decimal,
) -> Totals:
    """Totals for the five objectives from a set of allocations."""
    as_of = ctx.snapshot.as_of
    closed = tuple(
        sorted((a.loan_id, a.new_payoff_date or as_of) for a in allocations if a.closes_loan)
    )
    freed_dates: list[dt.date] = []
    freed = ZERO
    for a in allocations:
        loan = ctx.loans[a.loan_id]
        if a.closes_loan:
            freed += loan.emi
            freed_dates.append(a.new_payoff_date or as_of)
        elif a.option == "reduce_emi" and loan.emi > a.new_emi:
            freed += loan.emi - a.new_emi
            freed_dates.append(as_of)
    paid = {a.loan_id: a.new_payoff_date for a in allocations}
    ends = [paid[i] if i in paid else finals.get(i) for i in ctx.loans]
    known = [e for e in ends if e is not None]
    cash = sum((a.amount + a.charge for a in allocations), start=ZERO)
    return Totals(
        interest_saved=q2(sum((a.interest_saved for a in allocations), start=ZERO)),
        charges=q2(sum((a.charge for a in allocations), start=ZERO)),
        emi_freed_monthly=q2(freed),
        emi_freed_from=min(freed_dates) if freed_dates else None,
        loans_closed=closed,
        debt_free_date=max(known) if known else None,
        liquidity_kept=q2(liquidity_bound - cash),
    )


def _effects(
    snapshot: InputSnapshot, allocations: Sequence[Allocation], freed: Decimal, flows_known: bool
) -> tuple[Decimal | None, Decimal | None, str | None]:
    """Disposable-income and debt-component change (US4); unknown with a reason when F11/F12 are."""
    reasons = []
    income_change: Decimal | None = freed if flows_known else None
    if not flows_known:
        reasons.append(
            "Unknown: the forecast is not available, so the effect on disposable income is not shown."
        )
    h = snapshot.debt_health
    debt: Decimal | None = None
    if (
        h.status == "current"
        and h.monthly_income
        and h.monthly_emis is not None
        and h.monthly_income > 0
    ):
        before = h.monthly_emis / h.monthly_income
        after = max(h.monthly_emis - freed, ZERO) / h.monthly_income
        debt = after - before
    else:
        reasons.append(
            "Unknown: the financial health score is not available, so the debt effect is not shown."
        )
    return income_change, debt, " ".join(reasons) or None


def _strategy(
    ctx: Context,
    cand_id: str,
    name: str,
    allocations: Sequence[Allocation],
    unallocated: Decimal,
    liquidity_bound: Decimal,
    note: str | None = None,
    monthly_flags: tuple[object, ...] = (),
    finals: dict[str, dt.date | None] | None = None,
) -> StrategyResult:
    base_ends = {i: ctx.base_end(i) for i in ctx.loans}
    totals = totals_of(ctx, allocations, finals or base_ends, liquidity_bound)
    income, debt, why = _effects(
        ctx.snapshot,
        allocations,
        totals.emi_freed_monthly,
        ctx.snapshot.forecast.status == "checked",
    )
    return StrategyResult(
        id=cand_id,
        name=name,
        allocations=tuple(allocations),
        unallocated=q2(unallocated),
        totals=totals,
        disposable_income_change=income,
        debt_component_change=debt,
        effects_reason=why,
        monthly_flags=monthly_flags,  # type: ignore[arg-type]
        note=note,
    )


def cost_profiles(
    snapshot: InputSnapshot, simulator: Simulator, alternative: Decimal | None = None
) -> tuple[InputSnapshot, tuple[LoanCostProfile, ...]]:
    """Every loan's cost profile (FR-003 to FR-006), with an optional alternative return."""
    if alternative is not None:
        snapshot = dataclasses.replace(snapshot, alternative_default=alternative)
    loans = tuple(sorted(snapshot.loans, key=lambda ln: ln.loan_id))
    snapshot = dataclasses.replace(snapshot, loans=loans)
    return snapshot, tuple(cost.profile(simulator, ln, snapshot) for ln in loans)


def evaluate(snapshot: InputSnapshot, request: EvaluationRequest, simulator: Simulator) -> Result:
    if request.mode not in ("lump_sum", "monthly_extra"):
        raise InvalidRequest("The mode must be lump_sum or monthly_extra.")
    weights = scoring.weights_for(request)
    alt = request.alternative_return
    if alt is not None:
        snapshot = dataclasses.replace(snapshot, alternative_default=alt)
    loans = tuple(sorted(snapshot.loans, key=lambda ln: ln.loan_id))
    snapshot = dataclasses.replace(snapshot, loans=loans)
    profiles = {ln.loan_id: cost.profile(simulator, ln, snapshot) for ln in loans}
    ctx = Context(simulator, snapshot, profiles, {ln.loan_id: ln for ln in loans})
    capacity0 = cap.capacity(snapshot)
    bound = capacity0.tier_capacity
    if capacity0.forecast_capacity is not None:
        bound = min(bound, capacity0.forecast_capacity)
    usable = [i for i in ctx.loans if ctx.usable(i)]
    assumptions = assumptions_for(snapshot, request)
    candidates = strategies.candidates(
        ctx, usable, request.owner_order, permute=request.mode == "lump_sum" or len(usable) <= 5
    )
    results: list[StrategyResult] = []
    seen: set[tuple[tuple[str, Decimal, str], ...]] = set()
    notes: list[str] = [
        f"{ctx.loans[i].label}: not available for prepayment."
        for i in ctx.loans
        if not ctx.usable(i)
    ]
    if request.mode == "lump_sum":
        amount = (
            request.amount
            if request.amount is not None
            else default_amount(capacity0, list(profiles.values()))
        )
        if amount <= 0:
            raise InvalidRequest("The amount to prepay must be more than zero.")
        amount = q2(amount)
        assumptions.append(Assumption("source", f"Amount analysed: {inr(amount)} of principal."))
        for c in candidates:
            allocs, left, why = strategies.allocate(ctx, c.order, amount, c.option)
            sig = tuple((a.loan_id, a.amount, a.option) for a in allocs)
            if sig in seen:
                continue
            seen.add(sig)
            notes.extend(n for n in why if n not in notes)
            results.append(_strategy(ctx, c.id, c.name, allocs, left, bound))
        if request.allocation_override:
            results.append(_adjusted(ctx, request, bound))
    else:
        extra = request.monthly_extra
        if extra is None or extra <= 0:
            raise InvalidRequest("Enter the amount to prepay each month.")
        amount = extra
        assumptions.append(
            Assumption(
                "rollover",
                "When a loan closes, its EMI "
                + (
                    "is added to the extra for the next loan."
                    if request.rollover
                    else "is not added to the extra."
                ),
            )
        )
        flagged = monthly.flags(
            snapshot.as_of,
            extra,
            snapshot.forecast.monthly_surplus if snapshot.forecast.status == "checked" else (),
        )
        for c in candidates:
            allocs, finals = monthly.run(ctx, c.order, extra, request.rollover)
            sig = tuple((a.loan_id, a.amount, str(a.new_payoff_date)) for a in allocs)
            if sig in seen:
                continue
            seen.add(sig)
            ends = {i: s.end_date for i, s in finals.items()}
            results.append(
                _strategy(
                    ctx, c.id, c.name, allocs, ZERO, bound, monthly_flags=flagged, finals=ends
                )
            )
    if all(not s.allocations for s in results) and not request.allocation_override:
        results = [
            _strategy(ctx, "none", "none", (), amount, bound, "No loan can take a prepayment now.")
        ]
    scored = scoring.score(results, weights)
    proposal, best = scoring.propose(scored, request.objective_ranking)
    chosen = next(s for s in scored if s.id == proposal.strategy_id)
    cash = amount + chosen.totals.charges if request.mode == "lump_sum" else extra
    capacity = cap.capacity(snapshot, cash)
    flags = _flags(snapshot, capacity, profiles.values())
    alternative = alternative_of(snapshot, alternative_given=alt is not None)
    return Result(
        as_of=snapshot.as_of,
        capacity=capacity,
        loan_costs=tuple(profiles[i] for i in ctx.loans),
        strategies=tuple(scored),
        best_by_objective=tuple((o, best[o]) for o in OBJECTIVES),
        proposal=proposal,
        trade_offs=_trade_offs(snapshot, capacity, chosen, profiles, notes),
        assumptions=tuple(assumptions),
        flags=flags,
        alternative_return=alternative,
    )


def alternative_of(snapshot: InputSnapshot, *, alternative_given: bool) -> AlternativeReturn | None:
    if snapshot.alternative_default is None:
        return None
    return AlternativeReturn(
        snapshot.alternative_default, "owner_override" if alternative_given else "f08_default"
    )


def _adjusted(ctx: Context, request: EvaluationRequest, bound: Decimal) -> StrategyResult:
    """The owner's own allocation, respected as far as each loan's restrictions allow."""
    allocs: list[Allocation] = []
    notes: list[str] = []
    wanted = {o.loan_id: o.option or "reduce_tenure" for o in request.allocation_override}
    for o in request.allocation_override:
        if o.loan_id not in ctx.loans or o.amount <= 0:
            raise InvalidRequest("Each adjusted amount needs one of your loans and more than zero.")
        loan = ctx.loans[o.loan_id]
        if not ctx.usable(o.loan_id):
            notes.append(f"{loan.label}: not available for prepayment.")
            continue
        amount = strategies.cap_for(loan, q2(o.amount))
        if amount < o.amount:
            notes.append(f"{loan.label}: reduced to {inr(amount)}, the most the loan can take.")
        allocs.append(strategies.allocation(ctx, loan, amount, wanted[o.loan_id]))
    return _strategy(ctx, ADJUSTED, ADJUSTED, allocs, ZERO, bound, " ".join(notes) or None)


def _flags(
    snapshot: InputSnapshot, capacity: CapacityResult, profiles: Sequence[LoanCostProfile] | object
) -> tuple[str, ...]:
    flags = []
    plist: list[LoanCostProfile] = list(profiles)  # type: ignore[arg-type]
    if any(p.data_status == "stale" for p in plist):
        flags.append("stale_data")
    if any(p.tax_effect == "unknown" for p in plist):
        flags.append("unknown_tax")
    if capacity.breach is not None:
        flags.append("over_capacity")
    if snapshot.forecast.status != "checked":
        flags.append("forecast_unchecked")
    if capacity.unknown_parts:
        flags.append("unknown_inputs")
    return tuple(flags)


def assumptions_for(snapshot: InputSnapshot, request: EvaluationRequest) -> list[Assumption]:
    items = [
        Assumption(
            "liquidity",
            "Capacity is money available now plus money accessible with notice, minus your emergency reserve and dues in the next 30 days, within the 90-day forecast.",
        ),
        Assumption(
            "charges",
            "Prepayment charges and the tax on them are taken from the interest saved, and counted in the cash needed.",
        ),
        Assumption(
            "tax",
            "Tax effects use the marginal rate as entered, with no cess added. A loan with an unknown rate has no tax effect applied.",
        ),
        Assumption(
            "opportunity_cost",
            "The alternative return is an assumption for comparison, not a forecast or a recommendation.",
        ),
        Assumption("rate_change", "Floating-rate loans stay at today's rate."),
        Assumption(
            "source",
            f"Figures are as of {snapshot.as_of.isoformat()}, from the records Truestead holds.",
        ),
    ]
    if any(ln.data_status == "stale" for ln in snapshot.loans):
        items.append(
            Assumption(
                "stale_data",
                "At least one loan has no reconciled statement in the last 3 months, so its figures may be out of date.",
            )
        )
    if snapshot.forecast.status != "checked":
        items.append(
            Assumption(
                "liquidity",
                "The 90-day forecast was not checked, so capacity is shown before the forecast check.",
            )
        )
    if request.mode == "lump_sum" and any(ln.kind == "card_revolving" for ln in snapshot.loans):
        items.append(
            Assumption(
                "horizon", "Revolving card balances are costed over 12 months at the card's rate."
            )
        )
    items.extend(Assumption("source", n) for n in snapshot.notes)
    return items


def _trade_offs(
    snapshot: InputSnapshot,
    capacity: CapacityResult,
    chosen: StrategyResult,
    profiles: dict[str, LoanCostProfile],
    notes: Sequence[str],
) -> tuple[str, ...]:
    out = [
        f"After this prepayment you keep {inr(chosen.totals.liquidity_kept)} above your reserve and dues."
    ]
    if capacity.notice_days is not None and capacity.accessible_with_notice > 0:
        out.append(
            f"{inr(capacity.accessible_with_notice)} of the money counted needs {capacity.notice_days} days' notice and may carry a penalty."
        )
    if chosen.totals.charges > 0:
        out.append(f"The lender's prepayment charges come to {inr(chosen.totals.charges)}.")
    if any(a.tax_effect < 0 for a in chosen.allocations):
        out.append("Prepaying reduces the interest you can deduct, so some tax benefit is lost.")
    if all(p.eligibility.status == "not_eligible" for p in profiles.values()) and profiles:
        firsts = sorted(
            p.eligibility.eligible_from for p in profiles.values() if p.eligibility.eligible_from
        )
        when = f" The first becomes eligible on {firsts[0].isoformat()}." if firsts else ""
        out.append("No loan can take a prepayment now." + when)
    out.extend(notes)
    return tuple(out)
