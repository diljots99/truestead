"""Part-payment and foreclosure calculators (research R13, R14). They compute and create nothing."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, replace
from decimal import Decimal

from pfm.loans.domain import amortisation as engine
from pfm.loans.domain.amortisation import PartPayment, TermSpec
from pfm.loans.domain.values import ChargeRule


@dataclass(frozen=True)
class Option:
    kind: str  # "tenure" or "emi"
    new_emi: Decimal
    end_date: dt.date | None
    months_saved: int
    total_interest: Decimal
    interest_saved: Decimal


@dataclass(frozen=True)
class PartPaymentResult:
    amount: Decimal
    charge: Decimal
    tax: Decimal
    charge_known: bool
    baseline_end: dt.date | None
    baseline_interest: Decimal
    options: tuple[Option, Option]
    assumptions: tuple[str, ...]


def part_payment(
    *,
    outstanding: Decimal,
    as_of: dt.date,
    terms: list[TermSpec],
    amount: Decimal,
    paid_on: dt.date,
    emi_day: int,
    method: str,
    emi_up: bool,
    rule: ChargeRule,
    paid_this_year: Decimal = Decimal(0),
) -> PartPaymentResult:
    """Both options for a part-payment: keep the EMI and shorten the loan, or keep the end date
    and lower the EMI. The EMI never rises and the end date never moves later."""
    if amount <= 0 or amount >= outstanding:
        raise engine.ScheduleError(
            "A part-payment must be above zero and less than the outstanding"
        )
    kwargs = dict(emi_day=emi_day, method=method, emi_up=emi_up)
    baseline = engine.build(outstanding, as_of, terms, **kwargs)  # type: ignore[arg-type]
    left = len([r for r in baseline.rows if r.due_date > paid_on])
    first_emi = baseline.rows[0].emi
    options = []
    for kind in ("tenure", "emi"):
        in_force = [
            replace(t, emi=first_emi, tenure_months=None)
            if kind == "tenure" and t.effective_from <= as_of
            else t
            for t in terms
        ]
        after = engine.build(
            outstanding,
            as_of,
            in_force,
            part_payments=[PartPayment(paid_on, amount, kind, left)],
            **kwargs,  # type: ignore[arg-type]
        )
        later = [r for r in after.rows if r.due_date > paid_on]
        new_emi = first_emi if kind == "tenure" or not later else min(later[0].emi, first_emi)
        options.append(
            Option(
                kind,
                new_emi,
                after.end_date,
                len(baseline.rows) - len(after.rows),
                after.total_interest,
                baseline.total_interest - after.total_interest,
            )
        )
    charge, tax = rule.charge_on(amount, paid_this_year)
    assumptions: tuple[str, ...] = (
        "Interest is worked out on the reducing balance with the rate recorded today.",
        "The payment is taken on the date you chose, with no other changes to the terms.",
    )
    if not rule.known:
        assumptions += ("The lender's prepayment charge is not recorded, so none is included.",)
    return PartPaymentResult(
        amount,
        charge,
        tax,
        rule.known,
        baseline.end_date,
        baseline.total_interest,
        (options[0], options[1]),
        assumptions,
    )


@dataclass(frozen=True)
class ForeclosureResult:
    principal: Decimal
    accrued_interest: Decimal
    charge: Decimal
    tax: Decimal
    total: Decimal
    charge_known: bool
    assumptions: tuple[str, ...]


def foreclosure(
    *,
    principal: Decimal,
    accrued_interest: Decimal,
    rule: ChargeRule,
    paid_this_year: Decimal = Decimal(0),
) -> ForeclosureResult:
    """Principal projected to the date, interest accrued to it, and the lender's charge. An
    estimate: the lender's own figure governs."""
    charge, tax = rule.charge_on(principal, paid_this_year)
    assumptions: tuple[str, ...] = (
        "This is an estimate. Confirm the exact amount with the lender.",
    )
    if not rule.known:
        assumptions += ("The lender's foreclosure charge is not recorded, so none is included.",)
    return ForeclosureResult(
        principal,
        accrued_interest,
        charge,
        tax,
        principal + accrued_interest + charge + tax,
        rule.known,
        assumptions,
    )
