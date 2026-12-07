"""Loan cost profiles, eligibility and net saving per rupee (FR-003 to FR-006).

All amortisation comes from the `Simulator` port; this module adds the tax effect, the charge and
the comparison. A loan whose schedule can't be worked out is shown with the reason, not dropped.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal

from pfm.optimizer.domain import tax_effect as tx
from pfm.optimizer.domain.model import (
    ONE,
    REDUCE_EMI,
    REDUCE_TENURE,
    Charge,
    Eligibility,
    InputSnapshot,
    LoanCostProfile,
    LoanState,
    SimResult,
    SimulationUnavailable,
    Simulator,
    q2,
    q6,
)

REFERENCE_AMOUNT = Decimal(100000)


@dataclass(frozen=True)
class Outcome:
    """What prepaying `amount` does to one loan, after tax and the lender's charge."""

    sim: SimResult
    gross_saved: Decimal
    tax_effect: Decimal  # change in the tax benefit (zero or negative)
    charge: Decimal
    net_saved: Decimal


def closing_amount(loan: LoanState) -> Decimal:
    return loan.outstanding_principal


def eligibility(loan: LoanState, as_of: dt.date) -> Eligibility:
    r = loan.restrictions
    if loan.outstanding_principal <= 0:
        return Eligibility("not_eligible", "This loan has nothing outstanding.")
    if r.lock_in_end is not None and r.lock_in_end > as_of:
        return Eligibility(
            "not_eligible", f"In lock-in until {r.lock_in_end.isoformat()}.", r.lock_in_end
        )
    if r.max_per_year is not None and r.used_this_year >= r.max_per_year:
        return Eligibility("not_eligible", "The lender's limit on prepayments this year is used.")
    return Eligibility("eligible")


def option_for(loan: LoanState, wanted: str) -> str:
    """The option to simulate: the one asked for if the lender allows it, else the one allowed."""
    if loan.kind == "card_revolving":
        return REDUCE_TENURE
    allowed = loan.restrictions.permitted_options
    if wanted in allowed:
        return wanted
    return allowed[0] if allowed else REDUCE_TENURE


def sim_option(option: str) -> str:
    return "emi" if option == REDUCE_EMI else "tenure"


def baseline(simulator: Simulator, loan: LoanState) -> SimResult:
    return simulator.simulate(loan.simulator_state, [], "tenure")


def outcome(
    simulator: Simulator,
    loan: LoanState,
    snapshot: InputSnapshot,
    amount: Decimal,
    option: str,
    base: SimResult | None = None,
) -> Outcome:
    """Prepay `amount` on the as-of date under `option` (memoised by the callers)."""
    ctx = tx.context(loan, snapshot.tax)
    before = base or baseline(simulator, loan)
    after = simulator.simulate(
        loan.simulator_state, [(snapshot.as_of, amount)], sim_option(option_for(loan, option))
    )
    lost = tx.benefit(after.rows, ctx) - tx.benefit(before.rows, ctx)
    gross = after.interest_saved
    return Outcome(after, gross, q2(lost), after.charge, q2(gross + lost - after.charge))


def charge_profile(loan: LoanState) -> Charge:
    on_amount = None if loan.charge_rate is None else q6(loan.charge_rate * (ONE + loan.gst_rate))
    return Charge(loan.charge_rate, loan.gst_rate, on_amount)


def profile(simulator: Simulator, loan: LoanState, snapshot: InputSnapshot) -> LoanCostProfile:
    ctx = tx.context(loan, snapshot.tax)
    elig = eligibility(loan, snapshot.as_of)
    eff = loan.nominal_rate
    net_per_rupee: Decimal | None = None
    note = None
    try:
        base = baseline(simulator, loan)
        eff = tx.effective_rate(loan, ctx, base.rows)
        ref = min(closing_amount(loan), REFERENCE_AMOUNT)
        if elig.status == "eligible" and ref > 0:
            net_per_rupee = q6(
                outcome(simulator, loan, snapshot, ref, REDUCE_TENURE, base).net_saved / ref
            )
    except SimulationUnavailable as exc:
        note = str(exc)
        elig = Eligibility("not_eligible", f"Can't be worked out: {exc}")
    r = loan.restrictions
    alt = snapshot.alternative_default
    return LoanCostProfile(
        loan_id=loan.loan_id,
        kind=loan.kind,
        label=loan.label,
        nominal_rate=loan.nominal_rate,
        effective_rate=eff,
        tax_effect=ctx.status,
        tax_note=ctx.note,
        charge=charge_profile(loan),
        eligibility=elig,
        outstanding_principal=q2(loan.outstanding_principal),
        closing_amount=q2(closing_amount(loan)),
        net_saving_per_rupee=net_per_rupee,
        alternative_difference_pp=None if alt is None else q6((eff - alt) * 100),
        data_status=loan.data_status,
        responsibility_share=loan.responsibility_share,
        legal_holder_note=loan.legal_holder_note,
        last_reconciled_on=loan.last_reconciled_on,
        restrictions={
            "lock_in_end": None if r.lock_in_end is None else r.lock_in_end.isoformat(),
            "min_prepayment": None if r.min_prepayment is None else format(r.min_prepayment, "f"),
            "max_per_year": None if r.max_per_year is None else format(r.max_per_year, "f"),
            "permitted_options": list(r.permitted_options),
        },
        note=note,
    )


__all__ = [
    "REFERENCE_AMOUNT",
    "Outcome",
    "baseline",
    "charge_profile",
    "closing_amount",
    "eligibility",
    "option_for",
    "outcome",
    "profile",
    "sim_option",
]
