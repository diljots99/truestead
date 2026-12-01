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


def trial_balance(as_of: dt.date) -> dict[str, object]:
    """Every account's net debit or credit as of a date; nets to zero per currency (FR-034)."""
    rows = (
        posted_lines(as_of)
        .values("ledger_account_id", "ledger_account__name", "ledger_account__type", "currency")
        .annotate(
            d=Sum(Case(When(side="D", then=F("amount")), default=_ZERO)),
            c=Sum(Case(When(side="C", then=F("amount")), default=_ZERO)),
        )
        .order_by("ledger_account__type", "ledger_account__name")
    )
    out: list[dict[str, object]] = []
    totals: dict[str, list[Decimal]] = {}
    for row in rows:
        net = row["d"] - row["c"]
        debit, credit = (net, Decimal(0)) if net >= 0 else (Decimal(0), -net)
        cur = row["currency"]
        t = totals.setdefault(cur, [Decimal(0), Decimal(0)])
        t[0] += debit
        t[1] += credit
        out.append(
            {
                "account_id": str(row["ledger_account_id"]),
                "account_name": row["ledger_account__name"],
                "type": row["ledger_account__type"],
                "debit": {"amount": Money(debit, cur).as_string(), "currency": cur},
                "credit": {"amount": Money(credit, cur).as_string(), "currency": cur},
            }
        )
    return {
        "as_of": as_of.isoformat(),
        "rows": out,
        "totals_by_currency": [
            {
                "currency": cur,
                "debit": Money(d, cur).as_string(),
                "credit": Money(c, cur).as_string(),
                "net": Money(d - c, cur).as_string(),
            }
            for cur, (d, c) in sorted(totals.items())
        ],
    }


def category_totals(date_from: dt.date, date_to: dt.date) -> list[dict[str, object]]:
    """Totals by each line's current category for a period; untagged lines count as Uncategorised.

    Expenses are debits minus credits; income is credits minus debits. Status is never read.
    """
    from django.db.models import OuterRef, Subquery

    from pfm.ledger.infrastructure.models import Category, CategoryTag

    current = (
        CategoryTag.objects.filter(line=OuterRef("pk"))
        .order_by("-version")
        .values("category_id")[:1]
    )
    rows = (
        posted_lines(date_to)
        .filter(
            entry__entry_date__gte=date_from,
            ledger_account__type__in=[LedgerAccount.Type.INCOME, LedgerAccount.Type.EXPENSE],
        )
        .annotate(cat=Subquery(current))
        .values("cat", "ledger_account__type", "currency")
        .annotate(
            d=Sum(Case(When(side="D", then=F("amount")), default=_ZERO)),
            c=Sum(Case(When(side="C", then=F("amount")), default=_ZERO)),
        )
    )
    fallback = {c.kind: c for c in Category.objects.filter(is_uncategorised=True)}
    names = {c.id: c for c in Category.objects.all()}
    sums: dict[tuple[uuid.UUID, str], Decimal] = {}
    for row in rows:
        kind = row["ledger_account__type"]
        category = names[row["cat"]] if row["cat"] else fallback[kind]
        amount = row["d"] - row["c"] if kind == LedgerAccount.Type.EXPENSE else row["c"] - row["d"]
        key = (category.id, row["currency"])
        sums[key] = sums.get(key, Decimal(0)) + amount
    result = []
    for (category_id, cur), total in sums.items():
        category = names[category_id]
        result.append(
            {
                "category_id": str(category_id),
                "name": category.name,
                "kind": category.kind,
                "total": {"amount": Money(total, cur).as_string(), "currency": cur},
            }
        )
    return sorted(result, key=lambda r: (r["kind"], r["name"]))
