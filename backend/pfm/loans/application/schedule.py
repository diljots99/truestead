"""Schedule and projection: past rows are facts, future rows are labelled projections (US5,
research R8, R9). Nothing is stored; if the inputs are Unknown there is no projection and the
answer says why (FR-004)."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field, replace
from decimal import Decimal

from pfm.accounts.application.loan_port import LoanAccount
from pfm.loans.application import core, read_models, terms
from pfm.loans.domain import amortisation as engine
from pfm.loans.domain.amortisation import ScheduleError, TermSpec
from pfm.loans.infrastructure.models import LenderScheduleRow, Loan


@dataclass(frozen=True)
class Projection:
    available: bool
    reason: str | None
    schedule: engine.Schedule | None
    assumptions: tuple[str, ...] = ()
    start: dt.date | None = None
    opening: Decimal | None = None


def projection_terms(loan: Loan, start: dt.date) -> list[TermSpec] | None:
    """The engine's terms, with a tenure stated at an earlier date reduced by the months since."""
    specs = core.term_specs(loan)
    if specs is None:
        return None
    out = []
    for spec in specs:
        if spec.emi is None and spec.tenure_months is not None and spec.effective_from < start:
            left = max(spec.tenure_months - terms.months_between(spec.effective_from, start), 1)
            spec = replace(spec, tenure_months=left)
        out.append(spec)
    return out


def projection(
    loan: Loan,
    account: LoanAccount,
    as_of: dt.date | None = None,
    outstanding: Decimal | None = None,
) -> Projection:
    start = as_of or core.today()
    opening = (
        outstanding if outstanding is not None else read_models.outstanding_on(loan, account, start)
    )
    if loan.repayment_pattern != Loan.Pattern.EMI:
        return Projection(False, "This loan has no fixed repayment schedule.", None)
    if opening is None:
        return Projection(False, "The outstanding amount isn't recorded.", None)
    specs = projection_terms(loan, start)
    if specs is None:
        return Projection(False, "The interest rate isn't recorded.", None)
    try:
        built = engine.build(
            opening,
            start,
            specs,
            emi_day=loan.emi_day,
            method=loan.interest_method,
            emi_up=loan.emi_rounding == "up",
        )
    except ScheduleError as exc:
        reason = str(exc)
        if "EMI or the remaining tenure" in reason:
            reason = "Neither the EMI nor the remaining tenure is recorded."
        return Projection(False, reason, None)
    assumptions = (
        f"Starts from the outstanding on {start.isoformat()}.",
        "Uses the rate and EMI in force and assumes no rate change or part-payment.",
        "Interest is "
        + (
            "worked out daily on the balance."
            if loan.interest_method == engine.DAILY_ACTUAL_365
            else "the monthly rate on the balance."
        ),
    )
    return Projection(True, None, built, assumptions, start, opening)


def outstanding_projected(loan: Loan, account: LoanAccount, day: dt.date) -> Decimal | None:
    """Outstanding on a future date from the projection; None (Unknown) if unknown."""
    today = core.today()
    if day <= today:
        return read_models.outstanding_on(loan, account, day)
    plan = projection(loan, account, today)
    if not plan.available or plan.schedule is None or plan.opening is None:
        return None
    return engine.outstanding_after(plan.schedule.rows, day, plan.opening)


@dataclass(frozen=True)
class ScheduleRow:
    due_date: dt.date
    kind: str  # fact | projection
    emi: Decimal
    interest: Decimal
    principal: Decimal
    closing: Decimal | None
    lender_emi: Decimal | None = None
    differs: bool = False


@dataclass(frozen=True)
class ScheduleView:
    rows: list[ScheduleRow]
    projection_available: bool
    reason: str | None
    assumptions: tuple[str, ...] = field(default=())


def view(loan: Loan, account: LoanAccount, tolerance: Decimal = Decimal("1.00")) -> ScheduleView:
    today = core.today()
    rows = [
        ScheduleRow(
            r.paid_on,
            "fact",
            Decimal(r.principal_amount) + Decimal(r.interest_amount) + Decimal(r.charges_amount),
            Decimal(r.interest_amount),
            Decimal(r.principal_amount),
            core.balance(account, r.paid_on) if account.opening_balance_known else None,
        )
        for r in read_models.current_repayments(loan)
        if r.kind in ("emi", "interest_only")
    ]
    plan = projection(loan, account, today)
    lender = {
        row.due_date: Decimal(row.emi)
        for row in LenderScheduleRow.objects.filter(loan=loan, superseded_by_id__isnull=True)
    }
    if plan.available and plan.schedule is not None:
        for r in plan.schedule.rows:
            theirs = lender.get(r.due_date)
            rows.append(
                ScheduleRow(
                    r.due_date,
                    "projection",
                    r.emi,
                    r.interest,
                    r.principal,
                    r.closing,
                    theirs,
                    theirs is not None and abs(theirs - r.emi) > tolerance,
                )
            )
    return ScheduleView(rows, plan.available, plan.reason, plan.assumptions)
