"""The ledger's public port for the obligations module (F08 research R5).

Matching reads posted payment lines and reversals through here; obligations never import ledger
internals. A payment line is a credit on a household asset or liability account: money leaving a
bank account or a charge landing on a card.
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass, field
from decimal import Decimal

from django.db.models import QuerySet

from pfm.ledger.infrastructure.models import JournalEntry, JournalLine, LedgerAccount


@dataclass(frozen=True)
class PaymentLine:
    line_id: uuid.UUID
    entry_id: uuid.UUID
    entry_date: dt.date
    entry_kind: str
    description: str
    memo: str
    amount: Decimal
    currency: str
    ledger_account_id: uuid.UUID
    account_name: str = ""
    # Where the entry came from, as recorded at posting (empty for imports and plain records).
    source_ref: dict[str, object] = field(default_factory=dict)


def _dto(row: JournalLine) -> PaymentLine:
    return PaymentLine(
        row.id,
        row.entry_id,
        row.entry.entry_date,
        row.entry.kind,
        row.entry.description,
        row.memo,
        row.amount,
        row.currency,
        row.ledger_account_id,
        row.ledger_account.name,
        dict(row.entry.source_ref or {}),
    )


def _outgoing() -> QuerySet[JournalLine]:
    return (
        JournalLine.objects.filter(
            side="C",
            entry__state=JournalEntry.State.POSTED,
            ledger_account__type__in=[LedgerAccount.Type.ASSET, LedgerAccount.Type.LIABILITY],
            ledger_account__is_system=False,
        )
        .exclude(entry__kind=JournalEntry.Kind.REVERSAL)
        .select_related("entry", "ledger_account")
    )


def outgoing_lines_for_entry(entry_id: uuid.UUID) -> list[PaymentLine]:
    return [_dto(r) for r in _outgoing().filter(entry_id=entry_id)]


def outgoing_lines_between(start: dt.date, end: dt.date) -> list[PaymentLine]:
    rows = _outgoing().filter(entry__entry_date__gte=start, entry__entry_date__lte=end)
    return [_dto(r) for r in rows.order_by("entry__entry_date")]


def get_line(line_id: uuid.UUID) -> PaymentLine | None:
    """A posted outgoing line by id, or None."""
    row = _outgoing().filter(id=line_id).first()
    return _dto(row) if row else None


def get_lines(line_ids: list[uuid.UUID]) -> list[PaymentLine]:
    """Posted outgoing lines among these ids, newest first."""
    rows = _outgoing().filter(id__in=line_ids).order_by("-entry__entry_date", "-entry__created_at")
    return [_dto(r) for r in rows]


def is_reversed(entry_id: uuid.UUID) -> bool:
    return JournalEntry.objects.filter(reverses_entry_id=entry_id).exists()


def reversed_entry_id(entry_id: uuid.UUID) -> uuid.UUID | None:
    """For a reversal entry, the entry it reverses."""
    return (
        JournalEntry.objects.filter(id=entry_id, kind=JournalEntry.Kind.REVERSAL)
        .values_list("reverses_entry_id", flat=True)
        .first()
    )


def is_reversed(entry_id: uuid.UUID) -> bool:
    return JournalEntry.objects.filter(reverses_entry_id=entry_id).exists()


def last_activity(ledger_account_id: uuid.UUID) -> dt.date | None:
    """Date of the newest posted line on an account."""
    return (
        JournalLine.objects.filter(
            ledger_account_id=ledger_account_id, entry__state=JournalEntry.State.POSTED
        )
        .order_by("-entry__entry_date")
        .values_list("entry__entry_date", flat=True)
        .first()
    )
