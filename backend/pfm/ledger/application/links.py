"""Counterpart links for one-sided transfers (FR-020, FR-040b, T060).

A transfer recorded from one side posts against Transfer in transit. Linking it to the entry for
the other side nets the transit account to zero; nothing is posted and nothing is edited.
"""

from __future__ import annotations

import uuid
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


def awaiting_counterpart(entry: JournalEntry) -> bool:
    """True for a posted transfer that touches Transfer in transit and has no counterpart yet."""
    if entry.kind != JournalEntry.Kind.TRANSFER or entry.state != JournalEntry.State.POSTED:
        return False
    transit = repositories.system_account("SYS-TRANSFER-IN-TRANSIT")
    return _transit_line(entry, transit.id) is not None and not is_linked(entry.id)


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
