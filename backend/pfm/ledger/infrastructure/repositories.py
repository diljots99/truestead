"""Tenant-scoped data access for the ledger (research R7), always through scoped managers."""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Iterable

from django.db import connection

from pfm.common import memo
from pfm.common.tenancy import current_tenant_id
from pfm.ledger.domain.entries import EntryDraft, Line
from pfm.ledger.infrastructure.models import (
    EntryStatus,
    JournalEntry,
    JournalLine,
    LedgerAccount,
    LedgerAccountParty,
)


def accounts_by_id(ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, LedgerAccount]:
    return {a.id: a for a in LedgerAccount.objects.filter(id__in=set(ids))}


def get_account(account_id: uuid.UUID) -> LedgerAccount:
    account: LedgerAccount = LedgerAccount.objects.get(id=account_id)
    return account


def system_account(code: str) -> LedgerAccount:
    account: LedgerAccount = memo.remember(
        ("system_account", current_tenant_id(), code),
        lambda: LedgerAccount.objects.get(code=code, is_system=True),
    )
    return account


def insert_entry(
    draft: EntryDraft,
    *,
    created_by: str,
    source_type: str,
    source_ref: dict[str, object],
    **extra: object,
) -> JournalEntry:
    entry: JournalEntry = JournalEntry.objects.create(
        entry_date=draft.entry_date,
        description=draft.description,
        kind=draft.kind,
        state=JournalEntry.State.DRAFT,
        source_type=source_type,
        source_ref=source_ref,
        created_by=created_by,
        **extra,
    )
    insert_lines(entry, draft.lines)
    return entry


def insert_lines(entry: JournalEntry, lines: Iterable[Line]) -> list[JournalLine]:
    rows = []
    for no, line in enumerate(lines, start=1):
        rows.append(
            JournalLine(
                tenant_id=entry.tenant_id,
                entry=entry,
                line_no=no,
                ledger_account_id=line.account_id,
                side=line.side.value,
                amount=line.amount.amount,
                currency=line.amount.currency,
                original_amount=line.original_amount.amount if line.original_amount else None,
                original_currency=line.original_amount.currency if line.original_amount else "",
                exchange_rate=line.exchange_rate,
                counterparty_person_id=line.counterparty_person_id,
                memo=line.memo,
            )
        )
    for row in rows:
        row.save(force_insert=True)
    return rows


def replace_draft_lines(entry: JournalEntry, lines: Iterable[Line]) -> None:
    """Drafts only: the app role cannot DELETE, so lines are replaced through the owner function."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT replace_draft_lines(%s)", [str(entry.id)])
    insert_lines(entry, lines)


def discard_draft(entry_id: uuid.UUID) -> bool:
    with connection.cursor() as cursor:
        cursor.execute("SELECT discard_draft_entry(%s)", [str(entry_id)])
        return bool(cursor.fetchone()[0])


def mark_posted(entry: JournalEntry, *, posted_by: str, posted_at: dt.datetime) -> None:
    JournalEntry.objects.filter(id=entry.id, state=JournalEntry.State.DRAFT).update(
        state=JournalEntry.State.POSTED, posted_by=posted_by, posted_at=posted_at
    )
    entry.state, entry.posted_by, entry.posted_at = JournalEntry.State.POSTED, posted_by, posted_at


def check_constraints_now() -> None:
    """Run deferred constraint triggers now, so errors surface inside the service call."""
    with connection.cursor() as cursor:
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
        cursor.execute("SET CONSTRAINTS ALL DEFERRED")


def add_status(
    entry: JournalEntry,
    status: str,
    reason: str,
    *,
    recorded_by: str,
    recorded_at: object,
    evidence_ref: dict[str, object] | None = None,
) -> EntryStatus:
    status_row: EntryStatus = EntryStatus.objects.create(
        entry=entry,
        status=status,
        reason=reason,
        evidence_ref=evidence_ref,
        recorded_by=recorded_by,
        recorded_at=recorded_at,
    )
    return status_row


def current_status(entry_id: uuid.UUID) -> str | None:
    row = (
        EntryStatus.objects.filter(entry_id=entry_id)
        .order_by("-recorded_at", "-id")
        .values_list("status", flat=True)
        .first()
    )
    return row


def account_ids_for_person(person_id: uuid.UUID) -> set[uuid.UUID]:
    return set(
        LedgerAccountParty.objects.filter(person_id=person_id).values_list(
            "ledger_account_id", flat=True
        )
    )
