"""Allocation of a lump sum across loans and the candidate strategies (research R6, R7).

Per-loan results depend only on `(loan, amount, option)`, so they are memoised in `Context`.
Greedy-by-order is exact for a given order (each loan's result is independent given its amount).
"""

from __future__ import annotations

import datetime as dt
import hashlib
import itertools
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal

from pfm.optimizer.domain import cost
from pfm.optimizer.domain.model import (
    REDUCE_EMI,
    REDUCE_TENURE,
    ZERO,
    Allocation,
    InputSnapshot,
    LoanCostProfile,
    LoanState,
    OptionEffect,
    SimResult,
    SimulationUnavailable,
    Simulator,
    q2,
)

MAX_PERMUTED_LOANS = 6


@dataclass
class Context:
    simulator: Simulator
    snapshot: InputSnapshot
    profiles: dict[str, LoanCostProfile]
    loans: dict[str, LoanState]
    _base: dict[str, SimResult] = field(default_factory=dict)
    _out: dict[tuple[str, Decimal, str], cost.Outcome] = field(default_factory=dict)

    def base(self, loan_id: str) -> SimResult:
        if loan_id not in self._base:
            self._base[loan_id] = cost.baseline(self.simulator, self.loans[loan_id])
        return self._base[loan_id]

    def base_end(self, loan_id: str) -> dt.date | None:
        """The loan's end date with no prepayment; None when its schedule can't be worked out."""
        try:
            return self.base(loan_id).end_date
        except SimulationUnavailable:
            return None

    def outcome(self, loan_id: str, amount: Decimal, option: str) -> cost.Outcome:
        key = (loan_id, amount, option)
        if key not in self._out:
            self._out[key] = cost.outcome(
                self.simulator,
                self.loans[loan_id],
                self.snapshot,
                amount,
                option,
                self.base(loan_id),
            )
        return self._out[key]

    def usable(self, loan_id: str) -> bool:
        p = self.profiles[loan_id]
        return p.eligibility.status == "eligible" and p.net_saving_per_rupee is not None


def cap_for(loan: LoanState, remaining: Decimal) -> Decimal:
    r = loan.restrictions
    cap = min(remaining, cost.closing_amount(loan))
    if r.max_per_prepayment is not None:
        cap = min(cap, r.max_per_prepayment)
    if r.max_per_year is not None:
        cap = min(cap, max(r.max_per_year - r.used_this_year, ZERO))
    return q2(cap)


def allocation(ctx: Context, loan: LoanState, amount: Decimal, wanted: str) -> Allocation:
    """The allocation of `amount` to a loan (raises SimulationUnavailable if it can't be worked)."""
    option = cost.option_for(loan, wanted)
    out = ctx.outcome(loan.loan_id, amount, option)
    closes = amount >= cost.closing_amount(loan)
    effects = []
    for opt in (
        loan.restrictions.permitted_options if loan.kind != "card_revolving" else (REDUCE_TENURE,)
    ):
        o = out if opt == option else ctx.outcome(loan.loan_id, amount, opt)
        freed = loan.emi if closes else o.sim.first_emi - o.sim.new_emi
        effects.append(OptionEffect(opt, o.sim.new_emi, o.sim.end_date, o.net_saved, freed))
    return Allocation(
        loan_id=loan.loan_id,
        amount=amount,
        charge=q2(out.charge),
        option=option if loan.kind != "card_revolving" else "not_applicable",
        closes_loan=closes,
        new_payoff_date=out.sim.end_date,
        new_emi=out.sim.new_emi,
        interest_saved=out.net_saved,
        tax_effect=out.tax_effect,
        options=tuple(effects),
    )


def allocate(
    ctx: Context, order: Sequence[str], amount: Decimal, wanted: str | Callable[[str], str]
) -> tuple[tuple[Allocation, ...], Decimal, tuple[str, ...]]:
    """Walk the order, fill each loan up to its cap, carry the remainder on (R6)."""
    remaining = q2(amount)
    out: list[Allocation] = []
    notes: list[str] = []
    for loan_id in order:
        if remaining <= 0:
            break
        loan = ctx.loans[loan_id]
        cap = cap_for(loan, remaining)
        minimum = loan.restrictions.min_prepayment
        closing = cost.closing_amount(loan)
        if cap <= 0 or (minimum is not None and cap < minimum and cap < closing):
            notes.append(f"{loan.label}: the amount left is below the lender's minimum prepayment.")
            continue
        choice = wanted(loan_id) if callable(wanted) else wanted
        try:
            out.append(allocation(ctx, loan, cap, choice))
        except SimulationUnavailable as exc:
            notes.append(f"{loan.label}: can't be worked out ({exc}).")
            continue
        remaining = q2(remaining - cap)
    return tuple(out), remaining, tuple(notes)


# ---------------------------------------------------------------- orders


def _score(ctx: Context, loan_id: str) -> tuple[Decimal, Decimal, Decimal, str]:
    """Avalanche key: net saving per rupee, effective rate, smaller balance, id (Q3)."""
    p = ctx.profiles[loan_id]
    saving = p.net_saving_per_rupee if p.net_saving_per_rupee is not None else Decimal("-1")
    return (-saving, -p.effective_rate, ctx.loans[loan_id].outstanding_principal, loan_id)


def avalanche(ctx: Context, ids: Sequence[str]) -> list[str]:
    return sorted(ids, key=lambda i: _score(ctx, i))


def snowball(ctx: Context, ids: Sequence[str]) -> list[str]:
    return sorted(ids, key=lambda i: (ctx.loans[i].outstanding_principal, i))


def emi_first(ctx: Context, ids: Sequence[str]) -> list[str]:
    def ratio(i: str) -> Decimal:
        loan = ctx.loans[i]
        return -(loan.emi / loan.outstanding_principal) if loan.outstanding_principal > 0 else ZERO

    return sorted(ids, key=lambda i: (ratio(i), i))


def mixed(ctx: Context, ids: Sequence[str], k: int) -> list[str]:
    head = snowball(ctx, ids)[:k]
    return head + avalanche(ctx, [i for i in ids if i not in head])


def owner_order(ctx: Context, ids: Sequence[str], wanted: Sequence[str]) -> list[str]:
    chosen = [i for i in wanted if i in ids]
    return chosen + sorted(i for i in ids if i not in chosen)


@dataclass(frozen=True)
class Candidate:
    id: str
    name: str
    order: tuple[str, ...]
    option: str
    note: str | None = None


def candidates(
    ctx: Context, ids: Sequence[str], wanted_order: Sequence[str], *, permute: bool = True
) -> list[Candidate]:
    """The named family, then (for up to six loans) every permutation; duplicates are the caller's
    to collapse by result."""
    named: list[Candidate] = [
        Candidate("avalanche", "avalanche", tuple(avalanche(ctx, ids)), REDUCE_TENURE),
        Candidate("snowball", "snowball", tuple(snowball(ctx, ids)), REDUCE_TENURE),
    ]
    if wanted_order:
        named.append(
            Candidate(
                "owner_order",
                "owner_order",
                tuple(owner_order(ctx, ids, wanted_order)),
                REDUCE_TENURE,
            )
        )
    for k in range(1, len(ids)):
        named.append(
            Candidate(f"mixed:{k}", f"mixed:{k}", tuple(mixed(ctx, ids, k)), REDUCE_TENURE)
        )
    named.append(Candidate("emi_first", "emi_first", tuple(emi_first(ctx, ids)), REDUCE_TENURE))
    for base in ("avalanche", "snowball", "emi_first"):
        source = next(c for c in named if c.id == base)
        named.append(Candidate(f"{base}:emi", f"{base} (reduce EMI)", source.order, REDUCE_EMI))
    out = list(named)
    if permute and 2 <= len(ids) <= MAX_PERMUTED_LOANS:
        for perm in itertools.permutations(sorted(ids)):
            digest = hashlib.sha256(",".join(perm).encode()).hexdigest()[:8]
            out.append(Candidate(f"permutation:{digest}", "permutation", perm, REDUCE_TENURE))
    return out
