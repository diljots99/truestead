"""Loan-to-value for a gold loan (US7, research R17): owed over the pledged gold's value."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal

from pfm.accounts.application.loan_port import LoanAccount
from pfm.loans.application import core, pledges, ports, read_models
from pfm.loans.application import settings as loan_settings
from pfm.loans.domain import ltv as domain
from pfm.loans.infrastructure.models import Loan


@dataclass(frozen=True)
class LtvResult:
    owed: Decimal | None
    gold_value: Decimal | None
    ltv_percent: Decimal | None
    warning_percent: Decimal
    max_percent: Decimal | None
    warning_trigger_rate: Decimal | None
    limit_trigger_rate: Decimal | None
    rate_date: dt.date | None
    reason: str | None


def compute(loan: Loan, account: LoanAccount, as_of: dt.date | None = None) -> LtvResult:
    day = as_of or core.today()
    warning = (
        Decimal(loan.ltv_warning_percent)
        if loan.ltv_warning_percent is not None
        else Decimal(loan_settings.get().ltv_warning_default_percent)
    )
    maximum = Decimal(loan.ltv_max_percent) if loan.ltv_max_percent is not None else None
    outstanding = read_models.outstanding_on(loan, account, day)
    if outstanding is None:
        return LtvResult(
            None,
            None,
            None,
            warning,
            maximum,
            None,
            None,
            None,
            "The outstanding amount isn't recorded.",
        )
    owed = outstanding + (
        read_models.accrued_interest(loan, account, outstanding, day) or Decimal(0)
    )
    total = Decimal(0)
    rate = None
    rate_date = None
    items = pledges.active_for(loan)
    if not items:
        return LtvResult(
            owed, None, None, warning, maximum, None, None, None, "No gold is pledged."
        )
    for pledge in items:
        value = ports.gold().value(
            Decimal(pledge.weight_grams), pledge.purity_karat, pledge.purity_fineness, day
        )
        if value is None:
            return LtvResult(
                owed,
                None,
                None,
                warning,
                maximum,
                None,
                None,
                None,
                "There is no gold rate to value the pledge.",
            )
        total += value.value
        if rate is None:
            rate, rate_date = value.rate_per_gram, value.rate_date
    ratio = domain.ltv_percent(owed, total)
    assert rate is not None
    return LtvResult(
        owed,
        total,
        ratio,
        warning,
        maximum,
        domain.trigger_from_current(rate, owed, total, warning),
        domain.trigger_from_current(rate, owed, total, maximum),
        rate_date,
        None,
    )
