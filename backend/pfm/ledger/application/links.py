"""Counterpart links for one-sided transfers (FR-020, FR-040b, T060).

A transfer recorded from one side posts against Transfer in transit. Linking it to the entry for
the other side nets the transit account to zero; nothing is posted and nothing is edited.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from decimal import Decimal

from django.db import transaction
from django.db.models import Exists, OuterRef, Q, QuerySet

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import Actor
from pfm.ledger.infrastructure import repositories
from pfm.ledger.infrastructure.models import EntryLink, JournalEntry, JournalLine


class NotACounterpart(Problem):
    code = "not_a_counterpart"
    title = "These entries can't be linked"


def _transit_line(entry: JournalEntry, transit_id: uuid.UUID) -> JournalLine | None:
    return JournalLine.objects.filter(entry=entry, ledger_account_id=transit_id).first()


def current_links(entry_id: uuid.UUID) -> QuerySet[EntryLink]:
    """Counterpart links on an entry that nobody has undone."""
    undone = EntryLink.objects.filter(unlinks_link_id=OuterRef("pk"))
    return EntryLink.objects.filter(
        Q(from_entry_id=entry_id) | Q(to_entry_id=entry_id),
        link_type=EntryLink.LinkType.TRANSFER_COUNTERPART,
        unlinks_link__isnull=True,
    ).filter(~Exists(undone))


def is_linked(entry_id: uuid.UUID) -> bool:
    return current_links(entry_id).exists()


def linked_among(entry_ids: Iterable[uuid.UUID]) -> set[uuid.UUID]:
    """Which of these entries have a counterpart link that nobody has undone (one query)."""
    ids = set(entry_ids)
    undone = EntryLink.objects.filter(unlinks_link_id=OuterRef("pk"))
    rows = (
        EntryLink.objects.filter(
            Q(from_entry_id__in=ids) | Q(to_entry_id__in=ids),
            link_type=EntryLink.LinkType.TRANSFER_COUNTERPART,
            unlinks_link__isnull=True,
        )
        .filter(~Exists(undone))
        .values_list("from_entry_id", "to_entry_id")
    )
    return {e for pair in rows for e in pair} & ids


def awaiting_counterparts(entries: Iterable[JournalEntry]) -> set[uuid.UUID]:
    """The posted transfers among `entries` that touch Transfer in transit and have no
    counterpart yet, in a fixed number of queries."""
    posted = [
        e
        for e in entries
        if e.kind == JournalEntry.Kind.TRANSFER and e.state == JournalEntry.State.POSTED
    ]
    if not posted:
        return set()
    transit = repositories.system_account("SYS-TRANSFER-IN-TRANSIT")
    touching = set(
        JournalLine.objects.filter(
            entry_id__in=[e.id for e in posted], ledger_account_id=transit.id
        ).values_list("entry_id", flat=True)
    )
    return touching - linked_among(touching)


def awaiting_counterpart(entry: JournalEntry) -> bool:
    """True for a posted transfer that touches Transfer in transit and has no counterpart yet."""
    return entry.id in awaiting_counterparts([entry])


@transaction.atomic
def link_counterpart(
    entry: JournalEntry, other: JournalEntry, actor: Actor, audit: AuditActor
) -> EntryLink:
    """Link two one-sided transfers: one sent money, the other received the same amount."""
    if not actor.is_owner:
        raise NotVisible("Only the owner can link the two sides of a transfer.")
    if entry.id == other.id:
        raise NotACounterpart("An entry can't be its own counterpart.")
    transit = repositories.system_account("SYS-TRANSFER-IN-TRANSIT")
    mine, theirs = _transit_line(entry, transit.id), _transit_line(other, transit.id)
    if mine is None or theirs is None:
        raise NotACounterpart("Both entries must be transfers waiting for their other side.")
    if is_linked(entry.id) or is_linked(other.id):
        raise Conflict("One of these transfers is already linked.")
    if mine.side == theirs.side:
        raise NotACounterpart("One entry must be the money sent and the other the money received.")
    if mine.currency != theirs.currency or Decimal(mine.amount) != Decimal(theirs.amount):
        raise NotACounterpart("The two sides must be the same amount in the same currency.")
    sender, receiver = (entry, other) if mine.side == JournalLine.Side.DEBIT else (other, entry)
    link: EntryLink = EntryLink.objects.create(
        from_entry=sender,
        to_entry=receiver,
        link_type=EntryLink.LinkType.TRANSFER_COUNTERPART,
        created_by=audit.actor_id,
    )
    record_audit(
        audit,
        "link_counterpart",
        "journal_entry",
        entry.id,
        after={"counterpart_entry_id": str(other.id), "link_id": str(link.id)},
    )
    return link


@transaction.atomic
def link_entries(
    sender: JournalEntry, receiver: JournalEntry, actor: Actor, audit: AuditActor
) -> EntryLink:
    """Link the entry that sent money to the entry that received it, whatever their other sides.

    The accounts module reclassifies income or expense sides to Transfer in transit first, so
    the transit account nets to zero (F02 R8). Nothing is posted here and nothing is edited.
    """
    if not actor.is_owner:
        raise NotVisible("Only the owner can link the two sides of a transfer.")
    if sender.id == receiver.id:
        raise NotACounterpart("An entry can't be its own counterpart.")
    if is_linked(sender.id) or is_linked(receiver.id):
        raise Conflict("One of these transfers is already linked.")
    link: EntryLink = EntryLink.objects.create(
        from_entry=sender,
        to_entry=receiver,
        link_type=EntryLink.LinkType.TRANSFER_COUNTERPART,
        created_by=audit.actor_id,
    )
    record_audit(
        audit,
        "link_counterpart",
        "journal_entry",
        sender.id,
        after={"counterpart_entry_id": str(receiver.id), "link_id": str(link.id)},
    )
    return link


@transaction.atomic
def unlink(link: EntryLink, reason: str, actor: Actor, audit: AuditActor) -> EntryLink:
    """Undo a counterpart link by appending an unlink row. The link row itself stays."""
    if not actor.is_owner:
        raise NotVisible("Only the owner can unlink a transfer.")
    if not reason.strip():
        raise Problem("Say why you are unlinking these entries.")
    if EntryLink.objects.filter(unlinks_link=link).exists():
        raise Conflict("These entries are already unlinked.")
    row: EntryLink = EntryLink.objects.create(
        from_entry=link.from_entry,
        to_entry=link.to_entry,
        link_type=EntryLink.LinkType.TRANSFER_COUNTERPART,
        unlinks_link=link,
        created_by=audit.actor_id,
    )
    record_audit(
        audit,
        "unlink_counterpart",
        "journal_entry",
        link.from_entry_id,
        after={"link_id": str(link.id), "unlink_id": str(row.id), "reason": reason},
    )
    return row
