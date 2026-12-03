"""Credit-line limits: available limit and the drawdown over-limit warning (US7, research R18)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from pfm.accounts.application.loan_port import LoanAccount
from pfm.loans.application import core, read_models
from pfm.loans.infrastructure.models import Loan


def drawdown_warning(
    loan: Loan, account: LoanAccount, amount: Decimal, on: dt.date | None = None
) -> str | None:
    """A plain-words warning when a drawdown would pass the limit or the limit has expired;
    None when it fits or the limit is unknown (never assumed zero)."""
    day = on or core.today()
    if loan.credit_limit is None:
        return None
    if loan.limit_valid_to is not None and day > loan.limit_valid_to:
        return "The credit limit has expired. Check with the lender before drawing more."
    outstanding = read_models.outstanding_on(loan, account, day) or Decimal(0)
    if outstanding + amount > Decimal(loan.credit_limit):
        return "This would take the loan over its credit limit."
    return None
