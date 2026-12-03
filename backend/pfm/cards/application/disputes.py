"""Disputed lines (FR-026): a disputed amount stays owed until the reversal arrives."""

from __future__ import annotations

import uuid
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.cards.application import holders as holder_rules
from pfm.cards.application import profiles
from pfm.cards.infrastructure.models import CardDispute
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import Actor
from pfm.ledger.application import accounts_port


def _get(profile: Any, dispute_id: uuid.UUID) -> CardDispute:
    row: CardDispute | None = CardDispute.objects.filter(id=dispute_id, profile=profile).first()
    if row is None:
        raise NotVisible("No such dispute.")
    return row


@transaction.atomic
def mark(
    actor: Actor, audit: AuditActor, account_id: uuid.UUID, entry_id: uuid.UUID, note: str | None
) -> CardDispute:
    profile, card = profiles.visible_profile(actor, account_id)
    holder_rules.require_line_rights(actor, profile, card, entry_id)
    if not accounts_port.entry_lines_on_account(card.ledger_account_id, [entry_id]):
        raise Problem("That entry isn't on this card.")
    if CardDispute.objects.filter(entry_id=entry_id, state=CardDispute.State.OPEN).exists():
        raise Conflict("This line is already disputed.")
    row: CardDispute = CardDispute.objects.create(
        profile=profile, entry_id=entry_id, note=note or None, created_by=audit.actor_id
    )
    record_audit(audit, "dispute_mark", "card_dispute", row.id, after={"entry_id": str(entry_id)})
    return row


@transaction.atomic
def resolve(
    actor: Actor,
    audit: AuditActor,
    account_id: uuid.UUID,
    dispute_id: uuid.UUID,
    *,
    state: str,
    reversal_entry_id: uuid.UUID | None = None,
    note: str | None = None,
) -> CardDispute:
    profile, card = profiles.visible_profile(actor, account_id)
    row = _get(profile, dispute_id)
    holder_rules.require_line_rights(actor, profile, card, row.entry_id)
    if row.state != CardDispute.State.OPEN:
        raise Conflict("This dispute is already settled.")
    if state not in (CardDispute.State.REVERSED, CardDispute.State.REJECTED):
        raise Problem("A dispute ends as reversed or rejected.")
    if state == CardDispute.State.REVERSED:
        if reversal_entry_id is None or not accounts_port.entry_lines_on_account(
            card.ledger_account_id, [reversal_entry_id]
        ):
            raise Problem("Pick the credit on this card that reversed the charge.")
        row.reversal_entry_id = reversal_entry_id
    row.state = state
    if note is not None:
        row.note = note
    row.save()
    record_audit(
        audit,
        "dispute_" + state,
        "card_dispute",
        row.id,
        after={"reversal_entry_id": str(reversal_entry_id) if reversal_entry_id else None},
    )
    return row


def dispute_json(row: CardDispute) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "entry_id": str(row.entry_id),
        "state": row.state,
        "reversal_entry_id": str(row.reversal_entry_id) if row.reversal_entry_id else None,
        "note": row.note,
    }


def list_json(actor: Actor, account_id: uuid.UUID) -> list[dict[str, Any]]:
    profile, _ = profiles.visible_profile(actor, account_id)
    return [
        dispute_json(d) for d in CardDispute.objects.filter(profile=profile).order_by("-created_at")
    ]
