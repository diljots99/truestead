"""The ledger's read-only reporting port for the net-worth dashboard (F07 research R10, T011).

Grouped, tenant-scoped queries: the dashboard never loops per account or per month. Nothing here
knows about shares or people; attribution happens in `pfm.networth` through the share resolver.
Income and expense come from the income and expense accounts, so transfers, card payments, loan
principal and investment purchases (which touch only asset and liability accounts) never appear.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from django.db.models import Case, DecimalField, Exists, F, OuterRef, Sum, Value, When

from pfm.ledger.application.queries import DEBIT_NORMAL, _current_category_subquery, posted_lines
from pfm.ledger.infrastructure.models import (
    Category,
    JournalEntry,
    JournalLine,
    LedgerAccount,
    Period,
)

_ZERO = Value(Decimal(0), output_field=DecimalField(max_digits=19, decimal_places=4))
INCOME = "income"
EXPENSE = "expense"


@dataclass(frozen=True)
class PeriodRow:
    """Income or expense for one month, one category and one cash-side ledger account."""

    month: str  # YYYY-MM
    kind: str  # income | expense
    category_id: uuid.UUID
    category_name: str
    uncategorised: bool
    cash_account_id: uuid.UUID | None  # None: no asset or liability counter line
    amount: Decimal  # positive means income earned or money spent; a refund nets against it


@dataclass(frozen=True)
class ChangedEntry:
    entry_id: uuid.UUID
    entry_date: dt.date
    posted_at: dt.datetime


def _month(day: dt.date) -> str:
    return f"{day.year:04d}-{day.month:02d}"


def period_totals(start: dt.date, end: dt.date) -> list[PeriodRow]:
    """Income and expense by month, category and cash-side account between two dates (inclusive).

    A line's amount is attributed to the asset or liability accounts of its entry pro rata over
    their counter lines (research R10). Two queries, whatever the size of the period.
    """
    # Plain rows, not model instances: a year of lines is tens of thousands, and building a
    # JournalLine and its entry and account for each cost more than the queries did.
    lines = list(
        posted_lines(end)
        .filter(
            entry__entry_date__gte=start,
            ledger_account__type__in=[LedgerAccount.Type.INCOME, LedgerAccount.Type.EXPENSE],
        )
        .annotate(cat=_current_category_subquery())  # type: ignore[no-untyped-call]
        .values_list(
            "entry_id", "amount", "side", "cat", "ledger_account__type", "entry__entry_date"
        )
    )
    if not lines:
        return []
    counters: dict[uuid.UUID, list[tuple[uuid.UUID, Decimal]]] = {}
    for entry_id, account_id, amount in JournalLine.objects.filter(
        entry_id__in={row[0] for row in lines},
        ledger_account__type__in=[LedgerAccount.Type.ASSET, LedgerAccount.Type.LIABILITY],
    ).values_list("entry_id", "ledger_account_id", "amount"):
        counters.setdefault(entry_id, []).append((account_id, amount))
    categories = {c.id: c for c in Category.objects.all()}
    fallback = {c.kind: c for c in Category.objects.filter(is_uncategorised=True)}
    totals: dict[tuple[str, str, uuid.UUID, uuid.UUID | None], Decimal] = {}
    for entry_id, line_amount, side, cat, account_type, entry_date in lines:
        kind = EXPENSE if account_type == LedgerAccount.Type.EXPENSE else INCOME
        value = line_amount if (side == "D") == (kind == EXPENSE) else -line_amount
        category = categories[cat] if cat else fallback[kind]
        legs = counters.get(entry_id, [])
        weight_total = sum((amount for _, amount in legs), Decimal(0))
        if not legs or weight_total == 0:
            parts: list[tuple[uuid.UUID | None, Decimal]] = [(None, value)]
        else:
            parts = [(account, value * amount / weight_total) for account, amount in legs]
        month = _month(entry_date)
        for account, part in parts:
            key = (month, kind, category.id, account)
            totals[key] = totals.get(key, Decimal(0)) + part
    return [
        PeriodRow(
            month=month,
            kind=kind,
            category_id=category_id,
            category_name=categories[category_id].name,
            uncategorised=categories[category_id].is_uncategorised,
            cash_account_id=account,
            amount=amount,
        )
        for (month, kind, category_id, account), amount in sorted(
            totals.items(),
            key=lambda item: (item[0][0], item[0][1], str(item[0][2]), str(item[0][3])),
        )
    ]


def balances_as_of_many(
    account_ids: Sequence[uuid.UUID], dates: Sequence[dt.date]
) -> dict[tuple[uuid.UUID, dt.date], Decimal]:
    """Natural-direction balance of each ledger account on each date, from one grouped query."""
    if not account_ids or not dates:
        return {}
    last = max(dates)
    daily = (
        posted_lines(last)
        .filter(ledger_account_id__in=list(account_ids))
        .values("ledger_account_id", "ledger_account__type", "entry__entry_date")
        .annotate(
            d=Sum(Case(When(side="D", then=F("amount")), default=_ZERO)),
            c=Sum(Case(When(side="C", then=F("amount")), default=_ZERO)),
        )
    )
    movements: dict[uuid.UUID, list[tuple[dt.date, Decimal]]] = {}
    for row in daily:
        debit_normal = row["ledger_account__type"] in DEBIT_NORMAL
        net = row["d"] - row["c"] if debit_normal else row["c"] - row["d"]
        movements.setdefault(row["ledger_account_id"], []).append((row["entry__entry_date"], net))
    result: dict[tuple[uuid.UUID, dt.date], Decimal] = {}
    for account in account_ids:
        rows = movements.get(account, [])
        for day in dates:
            result[(account, day)] = sum((n for d, n in rows if d <= day), Decimal(0))
    return result


def entries_changed_since(as_of: dt.date, since: dt.datetime) -> list[ChangedEntry]:
    """Entries dated on or before `as_of` posted after `since` (back-dated corrections)."""
    rows = JournalEntry.objects.filter(
        state=JournalEntry.State.POSTED, entry_date__lte=as_of, posted_at__gt=since
    ).order_by("posted_at", "id")
    return [ChangedEntry(e.id, e.entry_date, e.posted_at) for e in rows if e.posted_at]


def locked_through(as_of: dt.date) -> dt.date | None:
    """The end of the latest locked month on or before `as_of`, or None."""
    this_month = _month(as_of)
    months = sorted(
        Period.objects.filter(state=Period.State.LOCKED, month__lte=this_month).values_list(
            "month", flat=True
        )
    )
    if not months:
        return None
    year, month = int(months[-1][:4]), int(months[-1][5:])
    nxt = dt.date(year + (month == 12), month % 12 + 1, 1)
    return min(nxt - dt.timedelta(days=1), as_of)


def uncategorised_line_count(as_of: dt.date) -> int:
    """Income and expense lines posted on or before `as_of` that have no category tag."""
    # NOT EXISTS: an anti-join, not a "latest tag" subquery evaluated for every line
    from pfm.ledger.infrastructure.models import CategoryTag

    tagged = CategoryTag.objects.filter(line=OuterRef("pk"))
    return int(
        posted_lines(as_of)
        .filter(ledger_account__type__in=[LedgerAccount.Type.INCOME, LedgerAccount.Type.EXPENSE])
        .filter(~Exists(tagged))
        .count()
    )
