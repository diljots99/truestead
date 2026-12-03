"""Retirement accounts: PPF maturity, projections kept apart from balances (FR-024)."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal


def financial_year_start(day: dt.date) -> dt.date:
    """1 April of the Indian financial year that contains `day`."""
    year = day.year if day.month >= 4 else day.year - 1
    return dt.date(year, 4, 1)


def ppf_maturity(opened_on: dt.date) -> dt.date:
    """A PPF account matures 15 financial years after the year it was opened: on 31 March of the
    sixteenth year from the start of the opening financial year."""
    return dt.date(financial_year_start(opened_on).year + 16, 3, 31)


@dataclass(frozen=True)
class RetirementSummary:
    balance: Decimal | None
    as_of: dt.date | None
    contributions_fy: Decimal
    interest_fy: Decimal
    employee_fy: Decimal
    employer_fy: Decimal
    projection: Decimal | None  # labelled, never added to the balance
    maturity_date: dt.date | None


def summarise(
    balance: Decimal | None,
    as_of: dt.date | None,
    rows: list[tuple[str, dt.date, Decimal]],
    today: dt.date,
    maturity_date: dt.date | None,
    projected_interest: Decimal | None = None,
) -> RetirementSummary:
    """Contributions and interest in the current FY from (type, date, amount) rows."""
    start = financial_year_start(today)
    inside = [(t, a) for t, d, a in rows if start <= d <= today]
    employee = sum((a for t, a in inside if t == "contribution_employee"), Decimal(0))
    employer = sum((a for t, a in inside if t == "contribution_employer"), Decimal(0))
    interest = sum((a for t, a in inside if t == "interest_credit"), Decimal(0))
    projection = (
        None if balance is None or projected_interest is None else balance + projected_interest
    )
    return RetirementSummary(
        balance, as_of, employee + employer, interest, employee, employer, projection, maturity_date
    )
