"""The ledger's public port for the accounts module (F02 research R2).

Everything F02 needs from the ledger goes through here: it creates backing accounts, drives who can
see an account, reads balances and posted lines, and records payment references. Nothing in this
module knows about financial-account concepts such as statements or holders' shares.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal

from django.db import transaction
from django.db.models import Case, DecimalField, F, Sum, Value, When

from pfm.common.clock import get_clock
from pfm.common.money import Money
from pfm.common.problems import NotVisible, Problem
from pfm.ledger.application.queries import DEBIT_NORMAL
from pfm.ledger.infrastructure import repositories
from pfm.ledger.infrastructure.models import (
    EntryReference,
    EntryStatus,
    JournalEntry,
    JournalLine,
    LedgerAccount,
    LedgerAccountParty,
)

_ZERO = Value(Decimal(0), output_field=DecimalField(max_digits=19, decimal_places=4))


@dataclass(frozen=True)
class PostedLine:
    """A posted journal line, as reconciliation and matching read it."""

    line_id: uuid.UUID
    entry_id: uuid.UUID
    entry_date: dt.date
    entry_kind: str
    description: str
    memo: str
    side: str  # "D" or "C"
    amount: Money
    ledger_account_id: uuid.UUID


@dataclass(frozen=True)
class AccountInfo:
    id: uuid.UUID
    name: str
    type: str
    currency: str
    state: str


def create_backing_account(
    *, name: str, type: str, currency: str, external_ref: uuid.UUID
) -> AccountInfo:
    """Create the ledger account behind a financial account: an asset, or a liability for a card."""
    if type not in (LedgerAccount.Type.ASSET, LedgerAccount.Type.LIABILITY):
        raise Problem("A financial account is backed by an asset or a liability account.")
    account = LedgerAccount.objects.create(
        code=f"FA-{external_ref.hex[:12].upper()}",
        name=name,
        type=type,
        currency=currency,
        external_ref=external_ref,
    )
    return AccountInfo(account.id, account.name, account.type, account.currency, account.state)


def get_account(ledger_account_id: uuid.UUID) -> AccountInfo:
    account: LedgerAccount | None = LedgerAccount.objects.filter(id=ledger_account_id).first()
    if account is None:
        raise NotVisible("No such ledger account.")
    return AccountInfo(account.id, account.name, account.type, account.currency, account.state)


def rename_account(ledger_account_id: uuid.UUID, name: str) -> None:
    LedgerAccount.objects.filter(id=ledger_account_id).update(name=name)


@transaction.atomic
def set_parties(
    ledger_account_id: uuid.UUID,
    holders: Iterable[uuid.UUID],
    responsible: Iterable[uuid.UUID],
) -> None:
    """Replace who is linked to an account. This drives which members can see it (FR-040a).

    A person who is both a holder and responsible gets one link, marked as a holder.
    """
    holder_ids = set(holders)
    responsible_ids = set(responsible) - holder_ids
    LedgerAccountParty.objects.filter(ledger_account_id=ledger_account_id).delete()
    LedgerAccountParty.objects.bulk_create(
        [
            LedgerAccountParty(
                ledger_account_id=ledger_account_id,
                person_id=person,
                relation=LedgerAccountParty.Relation.HOLDER,
                tenant_id=_tenant(),
            )
            for person in sorted(holder_ids, key=str)
        ]
        + [
            LedgerAccountParty(
                ledger_account_id=ledger_account_id,
                person_id=person,
                relation=LedgerAccountParty.Relation.RESPONSIBLE,
                tenant_id=_tenant(),
            )
            for person in sorted(responsible_ids, key=str)
        ]
    )


def _tenant() -> uuid.UUID:
    from pfm.common.tenancy import current_tenant_id

    return current_tenant_id()


def balances(
    ledger_account_ids: Sequence[uuid.UUID], as_of: dt.date | None
) -> dict[uuid.UUID, Money]:
    """Balance of each account in its natural direction, in one grouped query.

    An account with no posted lines has a zero balance; whether that means "Unknown" is the
    accounts module's decision (the opening balance may not be known).
    """
    accounts = {a.id: a for a in LedgerAccount.objects.filter(id__in=list(ledger_account_ids))}
    lines = JournalLine.objects.filter(
        ledger_account_id__in=list(accounts), entry__state=JournalEntry.State.POSTED
    )
    if as_of is not None:
        lines = lines.filter(entry__entry_date__lte=as_of)
    totals = {
        row["ledger_account_id"]: row
        for row in lines.values("ledger_account_id").annotate(
            d=Sum(Case(When(side="D", then=F("amount")), default=_ZERO)),
            c=Sum(Case(When(side="C", then=F("amount")), default=_ZERO)),
        )
    }
    result: dict[uuid.UUID, Money] = {}
    for account_id, account in accounts.items():
        row = totals.get(account_id)
        debits, credits = (row["d"], row["c"]) if row else (Decimal(0), Decimal(0))
        signed = debits - credits if account.type in DEBIT_NORMAL else credits - debits
        result[account_id] = Money(signed, account.currency)
    return result


def lines_in_range(
    ledger_account_id: uuid.UUID, start: dt.date | None, end: dt.date | None
) -> list[PostedLine]:
    """Posted lines on an account between two dates (inclusive), oldest first."""
    qs = JournalLine.objects.filter(
        ledger_account_id=ledger_account_id, entry__state=JournalEntry.State.POSTED
    ).select_related("entry")
    if start is not None:
        qs = qs.filter(entry__entry_date__gte=start)
    if end is not None:
        qs = qs.filter(entry__entry_date__lte=end)
    return [
        PostedLine(
            line_id=row.id,
            entry_id=row.entry_id,
            entry_date=row.entry.entry_date,
            entry_kind=row.entry.kind,
            description=row.entry.description,
            memo=row.memo,
            side=row.side,
            amount=Money(row.amount, row.currency),
            ledger_account_id=row.ledger_account_id,
        )
        for row in qs.order_by("entry__entry_date", "entry_id", "line_no")
    ]


def close_account(ledger_account_id: uuid.UUID) -> None:
    """Stop postings to the account (F01 refuses a closed account). The history stays."""
    updated = LedgerAccount.objects.filter(id=ledger_account_id).update(
        state=LedgerAccount.State.CLOSED
    )
    if not updated:
        raise NotVisible("No such ledger account.")


def reopen_account(ledger_account_id: uuid.UUID) -> None:
    updated = LedgerAccount.objects.filter(id=ledger_account_id).update(
        state=LedgerAccount.State.ACTIVE
    )
    if not updated:
        raise NotVisible("No such ledger account.")


def add_reference(
    entry_id: uuid.UUID, kind: str, value: str, source: str, created_by: str
) -> EntryReference:
    """Record a payment reference on an entry. The value is stored normalised (upper case, no
    separators), so equal references compare equal however they were typed."""
    if kind not in EntryReference.Kind.values or source not in EntryReference.Source.values:
        raise Problem("Unknown reference kind or source.")
    normal = "".join(ch for ch in value.upper() if ch.isalnum())
    if not normal:
        raise Problem("A reference needs letters or digits.")
    if not JournalEntry.objects.filter(id=entry_id).exists():
        raise NotVisible("No such entry.")
    existing: EntryReference | None = EntryReference.objects.filter(
        entry_id=entry_id, kind=kind, value=normal
    ).first()
    if existing is not None:
        return existing
    reference: EntryReference = EntryReference.objects.create(
        entry_id=entry_id, kind=kind, value=normal, source=source, created_by=created_by
    )
    return reference


def references_for(entry_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, list[tuple[str, str]]]:
    """(kind, value) references per entry."""
    found: dict[uuid.UUID, list[tuple[str, str]]] = {}
    for row in EntryReference.objects.filter(entry_id__in=list(entry_ids)).order_by("created_at"):
        found.setdefault(row.entry_id, []).append((row.kind, row.value))
    return found


def entries_with_reference(value: str) -> list[uuid.UUID]:
    """Entries carrying this (already normalised) reference."""
    return list(
        EntryReference.objects.filter(value=value).values_list("entry_id", flat=True).distinct()
    )


def posted_lines_by_ids(line_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, PostedLine]:
    """Posted lines by id (drafts are left out)."""
    rows = JournalLine.objects.filter(
        id__in=list(line_ids), entry__state=JournalEntry.State.POSTED
    ).select_related("entry")
    return {
        row.id: PostedLine(
            line_id=row.id,
            entry_id=row.entry_id,
            entry_date=row.entry.entry_date,
            entry_kind=row.entry.kind,
            description=row.entry.description,
            memo=row.memo,
            side=row.side,
            amount=Money(row.amount, row.currency),
            ledger_account_id=row.ledger_account_id,
        )
        for row in rows
    }


def mark_verified(
    entry_ids: Iterable[uuid.UUID], reason: str, evidence_ref: dict[str, object], recorded_by: str
) -> int:
    """Add a Verified status to each entry that is not already Verified (history is kept).
    Returns how many entries changed."""
    changed = 0
    for entry in JournalEntry.objects.filter(
        id__in=list(entry_ids), state=JournalEntry.State.POSTED
    ):
        if repositories.current_status(entry.id) == EntryStatus.Status.VERIFIED:
            continue
        repositories.add_status(
            entry,
            EntryStatus.Status.VERIFIED,
            reason,
            recorded_by=recorded_by,
            recorded_at=get_clock().now(),
            evidence_ref=evidence_ref,
        )
        changed += 1
    return changed
