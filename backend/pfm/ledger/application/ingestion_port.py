"""What statement ingestion (F03) may ask of the ledger (research R13).

Everything goes through the normal posting and correction services, so every rule (balanced
entries, locked months, audit, status history) applies exactly as for an owner entry. A statement
import posts many lines in ONE database transaction: all or nothing (SC-003).
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor
from pfm.audit.application.services import batch as batch_audit
from pfm.common import events, memo
from pfm.common.money import Money
from pfm.documents.application import links as document_links
from pfm.identity.application.membership import Actor
from pfm.ledger.application import accounts_port, periods, transactions
from pfm.ledger.application.events import EntriesPosted
from pfm.ledger.application.posting import PostingContext
from pfm.ledger.infrastructure.models import (
    EntryStatus,
    JournalEntry,
    JournalLine,
)

MATCH_WINDOW_DAYS = 3


@dataclass(frozen=True)
class LineToPost:
    key: str  # the caller's id for the line (returned with its entry id)
    date: dt.date
    description: str
    amount: Decimal  # positive
    direction: str  # debit: money out of (or owed up on) the account; credit: the reverse
    reference: str | None = None
    reference_kind: str = "other"
    locator: dict[str, Any] = field(default_factory=dict)
    printed_date: dt.date | None = (
        None  # the date the statement prints, when the entry is dated differently
    )


@dataclass(frozen=True)
class Candidate:
    entry_id: uuid.UUID
    date: dt.date
    amount: Decimal
    direction: str
    origin: str  # manual | alert
    status: str
    description: str
    references: tuple[str, ...]


def is_locked(date: dt.date) -> bool:
    """Whether the month of `date` is locked (such lines must not post, FR-022)."""
    return periods.is_locked(date)


def _status(value: str) -> str:
    return EntryStatus.Status.VERIFIED if value == "Verified" else EntryStatus.Status.INFERRED


@transaction.atomic
def post_lines(
    actor: Actor,
    audit: AuditActor,
    ledger_account_id: uuid.UUID,
    currency: str,
    lines: Sequence[LineToPost],
    *,
    document_id: uuid.UUID,
    import_id: uuid.UUID,
    status: str = "Verified",
    reason: str = "read from a statement and checked against its balances",
    origin: str = "statement",
) -> dict[str, uuid.UUID]:
    """Post one entry per line, uncategorised, linked to the document. Returns key -> entry id.

    Raises if any line fails (a locked month, an unbalanced entry): nothing is kept.
    """
    out: dict[str, uuid.UUID] = {}
    references: list[tuple[uuid.UUID, str, str]] = []
    placed: list[tuple[uuid.UUID, dict[str, Any] | None]] = []
    # One audit insert, one pass of each subscriber and one insert each for the references and
    # links, instead of a handful of queries for every line.
    with memo.read_scope(), batch_audit(), events.collect(EntriesPosted):
        for line in lines:
            ctx = PostingContext(
                actor=audit,
                source_type=JournalEntry.SourceType.DOCUMENT,
                status=_status(status),
                status_reason=reason,
                source_ref_extra={
                    "document_id": str(document_id),
                    "import_id": str(import_id),
                    "line_key": line.key,
                    "origin": origin,
                    **({"page": line.locator["page"]} if line.locator.get("page") else {}),
                    **(
                        {"printed_date": line.printed_date.isoformat()} if line.printed_date else {}
                    ),
                },
            )
            money = Money(line.amount, currency)
            debit = line.direction == "debit"
            request = transactions.TransactionRequest(
                kind="expense" if debit else "income",
                date=line.date,
                description=line.description[:500] or "Statement line",
                amount=money,
                from_account_id=ledger_account_id if debit else None,
                to_account_id=None if debit else ledger_account_id,
                reference=None,
            )
            entry = transactions.record(request, actor, ctx)
            if line.reference:
                references.append((entry.id, line.reference_kind, line.reference))
            placed.append(
                (
                    entry.id,
                    {k: v for k, v in line.locator.items() if k in ("page", "row")} or None,
                )
            )
            out[line.key] = entry.id
        accounts_port.add_references(references, "import", audit.actor_id)
        document_links.link_new(
            audit, document_id, "journal_entry", placed, is_evidence=status == "Verified"
        )
    return out


def confirm_entry(
    entry_ids: Iterable[uuid.UUID], document_id: uuid.UUID, import_id: uuid.UUID, by: str
) -> int:
    """An existing entry matched a statement line: add Verified with the statement as evidence."""
    return accounts_port.mark_verified(
        entry_ids,
        "confirmed by a statement line",
        {"document_id": str(document_id), "import_id": str(import_id)},
        by,
    )


def reverse_entries(
    actor: Actor, audit: AuditActor, entry_ids: Iterable[uuid.UUID], reason: str
) -> list[uuid.UUID]:
    """Reverse each entry (undo of an import); the reversals are dated like any correction."""
    ctx = PostingContext(
        actor=audit,
        source_type=JournalEntry.SourceType.DOCUMENT,
        status=EntryStatus.Status.DERIVED,
        status_reason=reason,
        relocate_locked=True,
    )
    with transaction.atomic():
        return [accounts_port.reverse_entry(actor, entry_id, reason, ctx) for entry_id in entry_ids]


def line_ids_on_account(
    entry_ids: Iterable[uuid.UUID], ledger_account_id: uuid.UUID
) -> list[uuid.UUID]:
    """The journal line of each entry that sits on this account (for clearing marks)."""
    return list(
        JournalLine.objects.filter(
            entry_id__in=list(entry_ids), ledger_account_id=ledger_account_id
        ).values_list("id", flat=True)
    )


def entry_summaries(entry_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, dict[str, Any]]:
    return {
        e.id: {"date": e.entry_date, "description": e.description}
        for e in JournalEntry.objects.filter(id__in=list(entry_ids))
    }


def candidate_entries(
    ledger_account_id: uuid.UUID, start: dt.date, end: dt.date
) -> list[Candidate]:
    """Posted entries on this account near [start, end] that no import has claimed.

    Manual entries (typed by the owner) and alert entries are the only candidates; entries read
    from a statement are never matched again.
    """
    lo = start - dt.timedelta(days=MATCH_WINDOW_DAYS)
    hi = end + dt.timedelta(days=MATCH_WINDOW_DAYS)
    rows = list(
        JournalLine.objects.filter(
            ledger_account_id=ledger_account_id,
            entry__state=JournalEntry.State.POSTED,
            entry__entry_date__range=(lo, hi),
            entry__kind__in=["income", "expense"],
        ).select_related("entry")
    )
    reversed_ids = set(
        JournalEntry.objects.filter(reverses_entry_id__in=[r.entry_id for r in rows]).values_list(
            "reverses_entry_id", flat=True
        )
    )
    refs = accounts_port.references_for([r.entry_id for r in rows])
    found = []
    for row in rows:
        entry = row.entry
        origin = entry.source_ref.get("origin")
        if entry.id in reversed_ids or entry.kind == "reversal":
            continue
        if entry.source_type == JournalEntry.SourceType.OWNER_ENTRY:
            kind = "manual"
        elif origin == "alert":
            kind = "alert"
        else:
            continue
        # A credit-side line is money out of an asset account and a purchase on a card: "debit".
        direction = "debit" if row.side == "C" else "credit"
        status = repositories_status(entry.id)
        found.append(
            Candidate(
                entry.id,
                entry.entry_date,
                row.amount,
                direction,
                kind,
                status,
                entry.description,
                tuple(v for _, v in refs.get(entry.id, [])),
            )
        )
    return found


def repositories_status(entry_id: uuid.UUID) -> str:
    from pfm.ledger.infrastructure import repositories

    return repositories.current_status(entry_id) or "Unknown"
