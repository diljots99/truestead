"""The ledger's public port for the payroll module: which posted bank credits could be a salary.

Payroll never reads the ledger's tables. It asks for credits of an exact amount in a date window and
decides for itself which one is the slip's net pay.
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from decimal import Decimal

from django.db.models import Exists, OuterRef

from pfm.ledger.infrastructure.models import JournalEntry, JournalLine, LedgerAccount

_NOT_SALARY = (JournalEntry.Kind.REVERSAL, JournalEntry.Kind.OPENING_BALANCE)


@dataclass(frozen=True)
class CreditInfo:
    entry_id: uuid.UUID
    entry_date: dt.date
    account_id: uuid.UUID


def entry_dates(entry_ids: list[uuid.UUID]) -> dict[uuid.UUID, dt.date]:
    """The posting date of each entry, in one query (a payslip list shows where its pay landed)."""
    return dict(JournalEntry.objects.filter(id__in=entry_ids).values_list("id", "entry_date"))


def credits_of(amount: Decimal, start: dt.date, end: dt.date) -> list[CreditInfo]:
    """Posted, unreversed money into an asset account (a bank account) of exactly `amount`."""
    reversed_ = JournalEntry.objects.filter(reverses_entry_id=OuterRef("entry_id"))
    lines = (
        JournalLine.objects.filter(
            side=JournalLine.Side.DEBIT,
            amount=amount,
            ledger_account__type=LedgerAccount.Type.ASSET,
            entry__state=JournalEntry.State.POSTED,
            entry__entry_date__range=(start, end),
        )
        .exclude(entry__kind__in=_NOT_SALARY)
        .exclude(Exists(reversed_))
        .select_related("entry")
        .order_by("entry__entry_date")
    )
    return [CreditInfo(ln.entry_id, ln.entry.entry_date, ln.ledger_account_id) for ln in lines]
