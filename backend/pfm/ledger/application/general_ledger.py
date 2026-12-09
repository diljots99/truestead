"""General ledger read model: posted journal lines across accounts, in posting order.

One page costs a fixed handful of queries however many lines the books hold: the page of lines,
the other lines of those entries (for "against account"), the opening balance, the running
balance carried in from earlier pages and the range totals. Pages are keyset-paged on
(entry date, entry id, line number), so a later page never rescans the earlier ones.

When one account is picked the balance column is that account's own running balance, in its
natural direction (assets and expenses debit-normal, the rest credit-normal). Across accounts a
running balance has no single meaning and would need every earlier line of every account, so the
page leaves it out.
"""

from __future__ import annotations

import base64
import binascii
import datetime as dt
import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.db.models import CharField, Exists, OuterRef, Q, QuerySet, Sum
from django.db.models.functions import Cast

from pfm.common.money import Money
from pfm.common.problems import NotVisible
from pfm.identity.application.membership import Actor
from pfm.ledger.application.queries import DEBIT_NORMAL, nature, posted_lines
from pfm.ledger.application.visibility import REDACTED_LABEL, can_see, get_visibility
from pfm.ledger.infrastructure.models import JournalLine, LedgerAccount

DEFAULT_PAGE = 100
MAX_PAGE = 500
_ORDER = ("entry__entry_date", "entry_id", "line_no")


class BadCursor(ValueError):
    """The cursor is not one this endpoint handed out."""


@dataclass(frozen=True)
class Position:
    """The last line of a page: the next page starts after it."""

    date: dt.date
    entry_id: uuid.UUID
    line_no: int

    def encode(self) -> str:
        raw = f"{self.date.isoformat()}|{self.entry_id}|{self.line_no}"
        return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")

    @classmethod
    def decode(cls, token: str) -> Position:
        try:
            padded = token + "=" * (-len(token) % 4)
            day, entry_id, line_no = base64.urlsafe_b64decode(padded).decode().split("|")
            return cls(dt.date.fromisoformat(day), uuid.UUID(entry_id), int(line_no))
        except (ValueError, binascii.Error) as exc:  # UnicodeDecodeError is a ValueError
            raise BadCursor("Not a valid cursor.") from exc


def _after(pos: Position) -> Q:
    same_day = Q(entry__entry_date=pos.date)
    return (
        Q(entry__entry_date__gt=pos.date)
        | (same_day & Q(entry_id__gt=pos.entry_id))
        | (same_day & Q(entry_id=pos.entry_id, line_no__gt=pos.line_no))
    )


def _net(qs: QuerySet[JournalLine], natural_debit: bool) -> Decimal:
    """Signed sum in the account's natural direction."""
    totals = qs.aggregate(d=Sum("amount", filter=Q(side="D")), c=Sum("amount", filter=Q(side="C")))
    debit, credit = totals["d"] or Decimal(0), totals["c"] or Decimal(0)
    return debit - credit if natural_debit else credit - debit


def _money(amount: Decimal, currency: str) -> dict[str, str]:
    return {"amount": Money(amount, currency).as_string(), "currency": currency}


def _balance(account: LedgerAccount, amount: Decimal) -> dict[str, str]:
    """A balance with plain-words ownership: a card or loan balance is money you owe."""
    shown = Money(amount, account.currency)
    return {**_money(amount, account.currency), "nature": nature(account, shown)}


def _base(
    actor: Actor,
    *,
    account_id: uuid.UUID | None,
    date_to: dt.date | None,
    search: str | None,
) -> QuerySet[JournalLine]:
    qs: QuerySet[JournalLine] = posted_lines(date_to)
    visible = get_visibility().visible_ids(actor)
    if visible is not None:
        mine = JournalLine.objects.filter(entry=OuterRef("entry_id"), ledger_account_id__in=visible)
        qs = qs.filter(Exists(mine))
    if account_id is not None:
        qs = qs.filter(ledger_account_id=account_id)
    if search:
        qs = qs.annotate(entry_text=Cast("entry_id", CharField())).filter(
            Q(entry__description__icontains=search) | Q(entry_text__istartswith=search)
        )
    return qs


def _against(
    ids: list[uuid.UUID], visible: set[uuid.UUID] | None
) -> dict[uuid.UUID, list[tuple[str, str, uuid.UUID]]]:
    """Every line of the page's entries (side, label, account), read once for the whole page."""
    found: dict[uuid.UUID, list[tuple[str, str, uuid.UUID]]] = {}
    lines = (
        JournalLine.objects.filter(entry_id__in=ids)
        .select_related("ledger_account")
        .order_by("line_no")
    )
    for line in lines:
        account = line.ledger_account
        shown = visible is None or account.id in visible or account.is_system
        label = account.name if shown else REDACTED_LABEL
        found.setdefault(line.entry_id, []).append((line.side, label, account.id))
    return found


def general_ledger(
    actor: Actor,
    *,
    account_id: uuid.UUID | None = None,
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    search: str | None = None,
    after: Position | None = None,
    limit: int = DEFAULT_PAGE,
) -> dict[str, Any]:
    account: LedgerAccount | None = None
    if account_id is not None:
        account = LedgerAccount.objects.filter(id=account_id).first()
        if account is None or not can_see(actor, account.id):
            raise NotVisible("No such account.")
    visible = get_visibility().visible_ids(actor)
    natural_debit = account is not None and account.type in DEBIT_NORMAL

    in_range = _base(actor, account_id=account_id, date_to=date_to, search=search)
    if date_from is not None:
        in_range = in_range.filter(entry__entry_date__gte=date_from)

    opening: Decimal | None = None
    running: Decimal | None = None
    if account is not None:
        before = posted_lines(None).filter(ledger_account=account)
        if date_from is not None:
            before = before.filter(entry__entry_date__lt=date_from)
            opening = _net(before, natural_debit)
        else:
            opening = Decimal(0)
        if not search:
            # the balance carried in from the pages already shown
            running = opening
            if after is not None:
                shown_already = _base(actor, account_id=account_id, date_to=date_to, search=None)
                if date_from is not None:
                    shown_already = shown_already.filter(entry__entry_date__gte=date_from)
                running += _net(shown_already.filter(~_after(after)), natural_debit)

    page_qs = in_range if after is None else in_range.filter(_after(after))
    page = list(page_qs.select_related("entry", "ledger_account").order_by(*_ORDER)[: limit + 1])
    more = len(page) > limit
    page = page[:limit]
    others = _against(list({row.entry_id for row in page}), visible)

    rows: list[dict[str, Any]] = []
    for row in page:
        line_account = row.ledger_account
        shown = visible is None or line_account.id in visible or line_account.is_system
        if running is not None and account is not None:
            running += row.amount if (row.side == "D") == natural_debit else -row.amount
        counter = [
            label
            for side, label, acc_id in others[row.entry_id]
            if side != row.side and acc_id != line_account.id
        ]
        money = _money(row.amount, row.currency)
        rows.append(
            {
                "entry_id": str(row.entry_id),
                "line_no": row.line_no,
                "date": row.entry.entry_date.isoformat(),
                "account_id": str(line_account.id) if shown else None,
                "account_name": line_account.name if shown else REDACTED_LABEL,
                "debit": money if row.side == "D" else None,
                "credit": money if row.side == "C" else None,
                "balance": _balance(account, running)
                if account is not None and running is not None
                else None,
                "kind": row.entry.kind,
                "description": row.entry.description,
                "against": list(dict.fromkeys(counter)),
            }
        )

    totals = [
        {
            "currency": t["currency"],
            "debit": Money(t["d"] or Decimal(0), t["currency"]).as_string(),
            "credit": Money(t["c"] or Decimal(0), t["currency"]).as_string(),
        }
        for t in in_range.values("currency")
        .annotate(d=Sum("amount", filter=Q(side="D")), c=Sum("amount", filter=Q(side="C")))
        .order_by("currency")
    ]
    closing: dict[str, str] | None = None
    if account is not None and opening is not None and not search:
        total = in_range  # the whole range, not just this page
        closing = _balance(account, opening + _net(total, natural_debit))
    last = page[-1] if page else None
    return {
        "account": {
            "id": str(account.id),
            "name": account.name,
            "type": account.type,
            "currency": account.currency,
        }
        if account is not None
        else None,
        "from": date_from.isoformat() if date_from else None,
        "to": date_to.isoformat() if date_to else None,
        "opening_balance": _balance(account, opening)
        if account is not None and opening is not None
        else None,
        "closing_balance": closing,
        "totals": totals,
        "next": Position(last.entry.entry_date, last.entry_id, last.line_no).encode()
        if more and last is not None
        else None,
        "results": rows,
    }
