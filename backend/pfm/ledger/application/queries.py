"""Balance and report queries: indexed aggregates over posted lines (research R14).

These queries never read entry status (FR-013a): Inferred entries count in full.
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from django.db.models import Case, DecimalField, F, Sum, Value, When

from pfm.common.money import Money
from pfm.ledger.infrastructure.models import JournalEntry, JournalLine, LedgerAccount

DEBIT_NORMAL = {LedgerAccount.Type.ASSET, LedgerAccount.Type.EXPENSE}
_ZERO = Value(Decimal(0), output_field=DecimalField(max_digits=19, decimal_places=4))


def posted_lines(as_of: dt.date | None = None):  # type: ignore[no-untyped-def]
    qs = JournalLine.objects.filter(entry__state=JournalEntry.State.POSTED)
    if as_of is not None:
        qs = qs.filter(entry__entry_date__lte=as_of)
    return qs


def _signed_sum(qs, debit_normal: bool) -> Decimal:  # type: ignore[no-untyped-def]
    totals = qs.aggregate(
        d=Sum(Case(When(side="D", then=F("amount")), default=_ZERO)),
        c=Sum(Case(When(side="C", then=F("amount")), default=_ZERO)),
    )
    d, c = totals["d"] or Decimal(0), totals["c"] or Decimal(0)
    return d - c if debit_normal else c - d


def account_balance(account: LedgerAccount, as_of: dt.date | None = None) -> Money:
    """Balance in the account's natural direction (assets/expenses debit, others credit)."""
    qs = posted_lines(as_of).filter(ledger_account=account)
    return Money(_signed_sum(qs, account.type in DEBIT_NORMAL), account.currency)


def nature(account: LedgerAccount, balance: Money) -> str:
    """Owned or owed, in plain language (US5): liabilities with a balance are owed."""
    if account.type == LedgerAccount.Type.LIABILITY:
        return "owed" if balance.amount >= 0 else "owned"
    return "owned" if balance.amount >= 0 else "owed"


def entries_for_account(account_id: uuid.UUID, as_of: dt.date | None = None):  # type: ignore[no-untyped-def]
    qs = JournalEntry.objects.filter(
        state=JournalEntry.State.POSTED, lines__ledger_account_id=account_id
    )
    if as_of is not None:
        qs = qs.filter(entry_date__lte=as_of)
    return qs.distinct().order_by("-entry_date", "-id")
