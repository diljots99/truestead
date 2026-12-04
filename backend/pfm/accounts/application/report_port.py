"""F02's read functions for financial reports (F11 plan: `classify()` and
`responsibility_shares_as_of()`). Nothing here changes anything.

Classification stays with the module that knows the account (research R2): reporting keeps no
mapping table. Only the last four characters of an account number ever leave this module.
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from decimal import Decimal

from pfm.accounts.application import holdings
from pfm.accounts.infrastructure import repositories
from pfm.accounts.infrastructure.models import FinancialAccount

T = FinancialAccount.Type
REPORT_CLASS: dict[str, str] = {
    T.SAVINGS: "cash",
    T.CURRENT: "cash",
    T.SALARY: "cash",
    T.CASH_WALLET: "cash",
    T.PREPAID_WALLET: "cash",
    T.CREDIT_CARD: "card",
    T.FIXED_DEPOSIT: "deposit",
    T.RECURRING_DEPOSIT: "deposit",
    T.LOAN: "loan",
    T.LOAN_RECEIVABLE: "receivable",
}


@dataclass(frozen=True)
class ClassifiedAccount:
    ledger_account_id: uuid.UUID
    financial_account_id: uuid.UUID
    name: str
    report_class: str
    currency: str
    last4: str | None
    open_date: dt.date


@dataclass(frozen=True)
class ShareRow:
    person_id: uuid.UUID
    legal_pct: Decimal
    responsibility_pct: Decimal


def classify() -> dict[uuid.UUID, ClassifiedAccount]:
    """Every financial account, keyed by its ledger account, with the class it reports under."""
    out: dict[uuid.UUID, ClassifiedAccount] = {}
    for account in repositories.accounts():
        if account.ledger_account_id is None:  # pragma: no cover - defensive: always linked
            continue
        out[account.ledger_account_id] = ClassifiedAccount(
            account.ledger_account_id,
            account.id,
            account.nickname,
            REPORT_CLASS.get(account.type, "other_asset"),
            account.currency,
            account.last4,
            account.open_date,
        )
    return out


def responsibility_shares_as_of(
    financial_account_id: uuid.UUID, day: dt.date
) -> tuple[ShareRow, ...]:
    """The share set in force on a date (empty before the first version)."""
    return tuple(
        ShareRow(s.person_id, s.legal_pct, s.responsibility_pct)
        for s in holdings.shares_for(financial_account_id, day)
    )


def share_change_dates(
    financial_account_id: uuid.UUID, start: dt.date, end: dt.date
) -> list[dt.date]:
    """Dates inside the interval on which a later share version took effect."""
    versions = sorted(repositories.versions(financial_account_id), key=lambda v: v.effective_from)
    return [v.effective_from for v in versions[1:] if start <= v.effective_from <= end]


def person_names() -> dict[uuid.UUID, str]:
    return holdings.person_names()
