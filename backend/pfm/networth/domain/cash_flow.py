"""Monthly cash flow: income, expenses and the one savings-rate function (US5, FR-013/FR-014)."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal

from pfm.common.decimal_context import round_half_up

RATE_PLACES = 4


def savings_rate(income: Decimal, expenses: Decimal) -> Decimal | None:
    """(income - expenses) / income at 4 places, half up; None when income is zero or less.

    This is the only place the rate is rounded."""
    if income <= 0:
        return None
    return round_half_up((income - expenses) / income, RATE_PLACES)


def is_month_to_date(month: str, as_of: dt.date) -> bool:
    return month == f"{as_of.year:04d}-{as_of.month:02d}"


@dataclass(frozen=True)
class ContributionAmount:
    kind: str  # epf_employee, epf_employer, nps_employee, nps_employer, eps_employer
    amount: Decimal | None
    source_ref: str = ""
    counted: bool = True


@dataclass(frozen=True)
class SavingsUse:
    net_invested: Decimal | None
    loan_principal_repaid: Decimal | None
    change_in_cash: Decimal | None
    difference: Decimal
    difference_causes: list[tuple[str, Decimal]] = field(default_factory=list)
    not_explained: Decimal = Decimal(0)


@dataclass(frozen=True)
class PeriodCashFlow:
    month: str
    month_to_date: bool
    income_take_home: Decimal
    contributions: list[ContributionAmount]
    income: Decimal
    expenses: Decimal
    net_savings: Decimal
    savings_rate: Decimal | None
    savings_rate_take_home_only: Decimal | None
    where_it_went: SavingsUse | None
    includes_uncategorised: Decimal
    unknown_contribution_months: list[str]


def build(
    month: str,
    as_of: dt.date,
    take_home: Decimal,
    expenses: Decimal,
    contributions: list[ContributionAmount],
    unknown_contribution_months: list[str],
    uncategorised: Decimal,
    where_it_went: SavingsUse | None,
    count_contributions: bool = True,
) -> PeriodCashFlow:
    """Income is take-home plus the contributions that are counted and known (EPS stays apart)."""
    counted = (
        sum((c.amount for c in contributions if c.counted and c.amount is not None), Decimal(0))
        if count_contributions
        else Decimal(0)
    )
    income = take_home + counted
    return PeriodCashFlow(
        month=month,
        month_to_date=is_month_to_date(month, as_of),
        income_take_home=take_home,
        contributions=contributions,
        income=income,
        expenses=expenses,
        net_savings=income - expenses,
        savings_rate=savings_rate(income, expenses),
        savings_rate_take_home_only=savings_rate(take_home, expenses),
        where_it_went=where_it_went,
        includes_uncategorised=uncategorised,
        unknown_contribution_months=unknown_contribution_months,
    )
