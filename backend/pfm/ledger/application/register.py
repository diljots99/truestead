"""An account's register: every posted line of one account with the balance after each line.

The running balance is a window function over all of the account's posted lines up to `as_of`, in
date order, so it is the true balance after that line whatever is filtered, sorted or paged on top.
Filters, visibility, sort and paging are applied after the window is computed (see `_after_window`).
The balance is in the account's natural direction, like `accounts_port.balances`: money held for an
asset, money owed for a liability.
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from decimal import Decimal

from django.db.models import Case, DecimalField, Exists, F, OuterRef, Q, Sum, When, Window
from django.db.models.expressions import RowRange

from pfm.common.money import Money
from pfm.identity.application.membership import Actor
from pfm.ledger.application.entries import visible_entries
from pfm.ledger.application.queries import DEBIT_NORMAL
from pfm.ledger.infrastructure.models import JournalEntry, JournalLine, LedgerAccount

_MONEY = DecimalField(max_digits=19, decimal_places=4)


@dataclass(frozen=True)
class RegisterRow:
    line_id: uuid.UUID
    entry: JournalEntry
    side: str
    amount: Money
    balance_after: Money


def _after_window(condition: Q) -> Q:
    """Make a filter run after the window function.

    A plain filter would shrink the lines before the running total is added up and the balance would
    be the sum of the visible rows. The always-false alternative `balance_after IS NULL` (a sum of
    real amounts is never null) makes Django apply the whole condition on the outer query, over the
    already computed balances.
    """
    return condition | Q(balance_after__isnull=True)


def account_register(
    actor: Actor,
    ledger_account_id: uuid.UUID,
    *,
    as_of: dt.date,
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    search: str | None = None,
    oldest_first: bool = False,
    offset: int = 0,
    limit: int = 50,
) -> tuple[list[RegisterRow], bool]:
    """One page of the account's lines, and whether more follow. A fixed number of queries."""
    account = LedgerAccount.objects.get(id=ledger_account_id)
    natural = JournalLine.Side.DEBIT if account.type in DEBIT_NORMAL else JournalLine.Side.CREDIT
    signed = Case(
        When(side=natural, then=F("amount")),
        default=-F("amount"),
        output_field=_MONEY,
    )
    order = ["entry__entry_date", "entry__created_at", "entry_id", "line_no"]
    lines = (
        JournalLine.objects.filter(
            ledger_account_id=ledger_account_id,
            entry__state=JournalEntry.State.POSTED,
            entry__entry_date__lte=as_of,
        )
        .annotate(
            balance_after=Window(
                Sum(signed),
                order_by=[F(name).asc() for name in order],
                frame=RowRange(start=None, end=0),
            )
        )
        .select_related("entry")
    )
    condition = Q(Exists(visible_entries(actor).filter(pk=OuterRef("entry_id"))))
    if date_from is not None:
        condition &= Q(entry__entry_date__gte=date_from)
    if date_to is not None:
        condition &= Q(entry__entry_date__lte=date_to)
    if search:
        condition &= Q(entry__description__icontains=search)
    lines = lines.filter(_after_window(condition))
    lines = lines.order_by(*(name if oldest_first else f"-{name}" for name in order))
    page = list(lines[offset : offset + limit + 1])
    rows = [
        RegisterRow(
            line_id=line.id,
            entry=line.entry,
            side=line.side,
            amount=Money(line.amount, line.currency),
            balance_after=Money(Decimal(line.balance_after), line.currency),  # type: ignore[attr-defined]
        )
        for line in page[:limit]
    ]
    return rows, len(page) > limit
