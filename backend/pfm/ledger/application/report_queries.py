"""Ledger reads for financial reports (F11 plan: Requirements this feature places on F01).

Public functions: `category_tree_as_of`, `category_totals_as_of`, `flows_by_leg`, `equity_postings`,
`net_debits`, `lines_for_drill_down`, `lock_cutoff`. They read posted lines only and never read entry
status (Inferred entries count in full). Tag cut-off: the latest tag version recorded on or before the
cut-off; a line with no such tag reports under its kind's Uncategorised category (F01 research R6).
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from django.db.models import Case, DecimalField, F, OuterRef, Q, Subquery, Sum, Value, When

from pfm.common.allocation import allocate_fairly
from pfm.common.money import Money
from pfm.ledger.application import queries
from pfm.ledger.infrastructure.models import (
    Category,
    CategoryTag,
    CategoryVersion,
    JournalLine,
    LedgerAccount,
    Period,
    PeriodEvent,
)

ZERO = Decimal(0)
_ZERO_EXPR = Value(Decimal(0), output_field=DecimalField(max_digits=19, decimal_places=4))
REALISED_GAIN_CODE = "SYS-REALISED-GAIN"


@dataclass(frozen=True)
class CategoryAsOf:
    id: uuid.UUID
    name: str
    parent_id: uuid.UUID | None
    kind: str
    is_uncategorised: bool
    active: bool


@dataclass(frozen=True)
class FlowLine:
    category_id: uuid.UUID
    carrier_account_id: uuid.UUID | None
    on: dt.date
    amount: Decimal
    entry_id: uuid.UUID
    ledger_account_id: uuid.UUID


@dataclass(frozen=True)
class Leg:
    entry_id: uuid.UUID
    ledger_account_id: uuid.UUID
    on: dt.date
    net_debit: Decimal


@dataclass(frozen=True)
class EquityLine:
    ledger_account_id: uuid.UUID
    name: str
    net_credit: Decimal
    entry_ids: tuple[uuid.UUID, ...]


def category_tree_as_of(cutoff: dt.datetime) -> list[CategoryAsOf]:
    """The category tree as it was at the cut-off (decision Q8).

    A category never changed has no history: its current state is its only state. Otherwise the
    latest recorded version on or before the cut-off applies (the earliest if none is that old)."""
    history: dict[uuid.UUID, list[CategoryVersion]] = defaultdict(list)
    for version in CategoryVersion.objects.order_by("version"):
        history[version.category_id].append(version)
    out: list[CategoryAsOf] = []
    for category in Category.objects.all():
        versions = history.get(category.id)
        if not versions:
            name, parent_id, active = category.name, category.parent_id, category.active
        else:
            seen = [v for v in versions if v.recorded_at <= cutoff] or versions[:1]
            name, parent_id, active = seen[-1].name, seen[-1].parent_id, seen[-1].active
        out.append(
            CategoryAsOf(
                category.id, name, parent_id, category.kind, category.is_uncategorised, active
            )
        )
    return out


def _tag_as_of(cutoff: dt.datetime) -> Subquery:
    return Subquery(
        CategoryTag.objects.filter(line=OuterRef("pk"), recorded_at__lte=cutoff)
        .order_by("-version")
        .values("category_id")[:1]
    )


def category_totals_as_of(
    start: dt.date, end: dt.date, cutoff: dt.datetime
) -> dict[uuid.UUID, Decimal]:
    """Natural-direction totals per category (expense debits less credits; income the reverse)."""
    rows = (
        queries.posted_lines(end)
        .filter(
            entry__entry_date__gte=start,
            ledger_account__type__in=[LedgerAccount.Type.INCOME, LedgerAccount.Type.EXPENSE],
        )
        .exclude(ledger_account__code=REALISED_GAIN_CODE)
        .annotate(cat=_tag_as_of(cutoff))
        .values("cat", "ledger_account__type")
        .annotate(
            d=Sum(Case(When(side="D", then=F("amount")), default=_ZERO_EXPR)),
            c=Sum(Case(When(side="C", then=F("amount")), default=_ZERO_EXPR)),
        )
    )
    fallback = {c.kind: c.id for c in Category.objects.filter(is_uncategorised=True)}
    out: dict[uuid.UUID, Decimal] = defaultdict(lambda: ZERO)
    for row in rows:
        kind = row["ledger_account__type"]
        cat = row["cat"] or fallback[kind]
        out[cat] += (
            row["d"] - row["c"] if kind == LedgerAccount.Type.EXPENSE else row["c"] - row["d"]
        )
    return dict(out)


def flows_by_leg(start: dt.date, end: dt.date, cutoff: dt.datetime) -> list[FlowLine]:
    """Income and expense lines in a range with the account that carried each entry.

    The carrier is the balance-sheet account on the entry's other side. An entry with several such
    legs is split across them in proportion to their amounts, with no paisa lost."""
    lines = list(
        queries.posted_lines(end)
        .filter(
            entry__entry_date__gte=start,
            ledger_account__type__in=[LedgerAccount.Type.INCOME, LedgerAccount.Type.EXPENSE],
        )
        .exclude(ledger_account__code=REALISED_GAIN_CODE)
        .annotate(cat=_tag_as_of(cutoff))
        .values(
            "entry_id",
            "entry__entry_date",
            "ledger_account_id",
            "ledger_account__type",
            "side",
            "amount",
            "cat",
        )
    )
    fallback = {c.kind: c.id for c in Category.objects.filter(is_uncategorised=True)}
    counters: dict[uuid.UUID, list[tuple[uuid.UUID, Decimal]]] = defaultdict(list)
    for leg in JournalLine.objects.filter(
        entry_id__in={ln["entry_id"] for ln in lines},
        ledger_account__type__in=[LedgerAccount.Type.ASSET, LedgerAccount.Type.LIABILITY],
    ).values("entry_id", "ledger_account_id", "amount"):
        counters[leg["entry_id"]].append((leg["ledger_account_id"], leg["amount"]))
    out: list[FlowLine] = []
    for ln in lines:
        kind = ln["ledger_account__type"]
        debit = ln["side"] == "D"
        natural = ln["amount"] if debit == (kind == LedgerAccount.Type.EXPENSE) else -ln["amount"]
        category = ln["cat"] or fallback[kind]
        carriers = counters.get(ln["entry_id"], [])
        if not carriers:
            out.append(
                FlowLine(
                    category,
                    None,
                    ln["entry__entry_date"],
                    natural,
                    ln["entry_id"],
                    ln["ledger_account_id"],
                )
            )
            continue
        weights = [amount for _, amount in carriers]
        parts = allocate_fairly(Money(abs(natural), "INR"), weights).parts
        sign = -1 if natural < 0 else 1
        for (account_id, _), part in zip(carriers, parts, strict=True):
            out.append(
                FlowLine(
                    category,
                    account_id,
                    ln["entry__entry_date"],
                    sign * part.amount,
                    ln["entry_id"],
                    ln["ledger_account_id"],
                )
            )
    return out


def net_debits(as_of: dt.date, since: dt.date | None = None) -> dict[uuid.UUID, Decimal]:
    """Debit less credit per ledger account, for entries dated up to `as_of` (and from `since`)."""
    qs = queries.posted_lines(as_of)
    if since is not None:
        qs = qs.filter(entry__entry_date__gte=since)
    rows = qs.values("ledger_account_id").annotate(
        d=Sum(Case(When(side="D", then=F("amount")), default=_ZERO_EXPR)),
        c=Sum(Case(When(side="C", then=F("amount")), default=_ZERO_EXPR)),
    )
    return {row["ledger_account_id"]: row["d"] - row["c"] for row in rows}


def legs_touching(start: dt.date, end: dt.date, touching: set[uuid.UUID]) -> list[Leg]:
    """Every leg of each entry in the range that has a leg on one of the `touching` accounts."""
    entry_ids = (
        queries.posted_lines(end)
        .filter(entry__entry_date__gte=start, ledger_account_id__in=touching)
        .values_list("entry_id", flat=True)
        .distinct()
    )
    rows = JournalLine.objects.filter(entry_id__in=list(entry_ids)).values(
        "entry_id", "ledger_account_id", "entry__entry_date", "side", "amount"
    )
    return [
        Leg(
            r["entry_id"],
            r["ledger_account_id"],
            r["entry__entry_date"],
            r["amount"] if r["side"] == "D" else -r["amount"],
        )
        for r in rows
    ]


def equity_postings(start: dt.date, end: dt.date) -> list[EquityLine]:
    """Postings to equity accounts in the range, by account (opening balances, adjustments)."""
    rows = list(
        queries.posted_lines(end)
        .filter(entry__entry_date__gte=start, ledger_account__type=LedgerAccount.Type.EQUITY)
        .values("ledger_account_id", "ledger_account__name", "side", "amount", "entry_id")
    )
    totals: dict[uuid.UUID, Decimal] = defaultdict(lambda: ZERO)
    names: dict[uuid.UUID, str] = {}
    entries: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    for r in rows:
        totals[r["ledger_account_id"]] += r["amount"] if r["side"] == "C" else -r["amount"]
        names[r["ledger_account_id"]] = r["ledger_account__name"]
        entries[r["ledger_account_id"]].add(r["entry_id"])
    return [
        EquityLine(i, names[i], totals[i], tuple(sorted(entries[i], key=str)))
        for i in sorted(totals, key=lambda k: names[k])
        if totals[i] != 0
    ]


def realised_gains(start: dt.date, end: dt.date) -> Decimal:
    """Credits less debits on the realised-gains income account in the range."""
    rows = (
        queries.posted_lines(end)
        .filter(entry__entry_date__gte=start, ledger_account__code=REALISED_GAIN_CODE)
        .aggregate(
            d=Sum(Case(When(side="D", then=F("amount")), default=_ZERO_EXPR)),
            c=Sum(Case(When(side="C", then=F("amount")), default=_ZERO_EXPR)),
        )
    )
    return (rows["c"] or ZERO) - (rows["d"] or ZERO)


def locked_months() -> set[str]:
    return set(Period.objects.filter(state=Period.State.LOCKED).values_list("month", flat=True))


def lock_cutoff(months: list[str]) -> dt.datetime | None:
    """When the last of these months was locked; None unless every month is locked now."""
    locked = locked_months()
    if not months or any(m not in locked for m in months):
        return None
    latest: dt.datetime | None = None
    for event in PeriodEvent.objects.filter(
        period__month__in=months, action=PeriodEvent.Action.LOCK
    ).order_by("at"):
        latest = event.at if latest is None or event.at > latest else latest
    return latest


def first_activity() -> dict[uuid.UUID, dt.date]:
    from django.db.models import Min

    rows = (
        queries.posted_lines().values("ledger_account_id").annotate(first=Min("entry__entry_date"))
    )
    return {r["ledger_account_id"]: r["first"] for r in rows}


def lines_for_drill_down(
    *,
    account_ids: list[uuid.UUID] | None = None,
    category_ids: list[uuid.UUID] | None = None,
    start: dt.date | None = None,
    end: dt.date | None = None,
    cutoff: dt.datetime,
    offset: int = 0,
    limit: int = 50,
    visible_accounts: set[uuid.UUID] | None = None,
) -> tuple[list[JournalLine], int, Decimal]:
    """Posted lines behind a figure, newest first, with the count and the natural-direction total."""
    qs = queries.posted_lines(end)
    if start is not None:
        qs = qs.filter(entry__entry_date__gte=start)
    if visible_accounts is not None:
        # a member sees an income or expense line only when its entry touches an account they hold
        touching = JournalLine.objects.filter(ledger_account_id__in=visible_accounts).values(
            "entry_id"
        )
        qs = qs.filter(Q(ledger_account_id__in=visible_accounts) | Q(entry_id__in=touching))
    if account_ids:
        qs = qs.filter(ledger_account_id__in=account_ids)
    if category_ids:
        qs = qs.filter(
            ledger_account__type__in=[LedgerAccount.Type.INCOME, LedgerAccount.Type.EXPENSE]
        )
        fallback = {
            c.id: c.kind
            for c in Category.objects.filter(is_uncategorised=True, id__in=category_ids)
        }
        qs = qs.annotate(cat=_tag_as_of(cutoff))
        cond = Q(cat__in=category_ids)
        for kind in fallback.values():
            cond |= Q(cat__isnull=True, ledger_account__type=kind)
        qs = qs.filter(cond)
    total = ZERO
    for ln in qs.select_related("ledger_account"):
        positive = ln.side == ("D" if ln.ledger_account.type in queries.DEBIT_NORMAL else "C")
        total += ln.amount if positive else -ln.amount
    count = qs.count()
    page = list(
        qs.select_related("entry", "ledger_account").order_by("-entry__entry_date", "-id")[
            offset : offset + limit
        ]
    )
    return page, count, total


@dataclass(frozen=True)
class AccountRow:
    id: uuid.UUID
    code: str
    name: str
    type: str
    currency: str
    parent_id: uuid.UUID | None
    is_system: bool


def ledger_accounts() -> list[AccountRow]:
    """Every ledger account of the household (reports classify them through their owners)."""
    return [
        AccountRow(a.id, a.code, a.name, a.type, a.currency, a.parent_id, a.is_system)
        for a in LedgerAccount.objects.all()
    ]
