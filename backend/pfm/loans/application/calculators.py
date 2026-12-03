"""Part-payment and foreclosure calculators as services (US6). They read and compute; they
create no ledger entry, repayment or audit change (FR-018)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from pfm.accounts.application.loan_port import LoanAccount
from pfm.loans.application import core, read_models, repayments, schedule
from pfm.loans.application.errors import InputsUnknown
from pfm.loans.domain import amortisation as engine
from pfm.loans.domain import calculators as domain
from pfm.loans.domain.amortisation import PartPayment, ScheduleError
from pfm.loans.domain.values import ChargeRule
from pfm.loans.infrastructure.models import Loan


def _inputs(loan: Loan, account: LoanAccount, on: dt.date) -> tuple[Decimal, list[engine.TermSpec]]:
    outstanding = schedule.outstanding_projected(loan, account, on)
    if outstanding is None:
        raise InputsUnknown("The outstanding amount isn't recorded, so this can't be worked out.")
    if loan.repayment_pattern != Loan.Pattern.EMI or loan.emi_day is None:
        raise InputsUnknown("This loan has no fixed EMI schedule to work from.")
    specs = schedule.projection_terms(loan, on)
    if specs is None:
        raise InputsUnknown("The interest rate isn't recorded, so this can't be worked out.")
    return outstanding, specs


def part_payment(
    loan: Loan, account: LoanAccount, amount: Decimal, on: dt.date
) -> domain.PartPaymentResult:
    outstanding, specs = _inputs(loan, account, on)
    try:
        return domain.part_payment(
            outstanding=outstanding,
            as_of=on,
            terms=specs,
            amount=amount,
            paid_on=on,
            emi_day=loan.emi_day or on.day,
            method=loan.interest_method,
            emi_up=loan.emi_rounding == "up",
            rule=ChargeRule.from_json(loan.prepayment_charge_rule),
            paid_this_year=repayments.paid_this_year(loan, on),
        )
    except ScheduleError as exc:
        raise InputsUnknown(str(exc)) from exc


def foreclosure(loan: Loan, account: LoanAccount, on: dt.date) -> domain.ForeclosureResult:
    outstanding, specs = _inputs(loan, account, on)
    today = core.today()
    if on <= today:
        accrued = read_models.accrued_interest(loan, account, outstanding, on) or Decimal(0)
    else:
        term = specs[-1]
        accrued = engine.period_interest(
            outstanding, term.annual_rate, engine.DAILY_ACTUAL_365, today, on
        )
    return domain.foreclosure(
        principal=outstanding,
        accrued_interest=accrued,
        rule=ChargeRule.from_json(loan.foreclosure_charge_rule),
        paid_this_year=repayments.paid_this_year(loan, on),
    )


__all__ = ["PartPayment", "foreclosure", "part_payment"]
