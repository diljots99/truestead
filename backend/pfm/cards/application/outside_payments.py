"""Payments from people outside the household (R6, FR-027, OQ-6)."""

from __future__ import annotations

import uuid

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.cards.application import profiles
from pfm.cards.infrastructure.models import CardOutsidePayment
from pfm.common.problems import Conflict, Problem
from pfm.identity.application.membership import Actor
from pfm.ledger.application import accounts_port


@transaction.atomic
def record(
    actor: Actor,
    audit: AuditActor,
    account_id: uuid.UUID,
    *,
    entry_id: uuid.UUID,
    treatment: str,
    payer_person_id: uuid.UUID | None = None,
    payer_name: str | None = None,
    confirmed: bool = False,
) -> CardOutsidePayment:
    """Mark a credit on the card as paid by someone outside. It counts for bill status only once
    confirmed. Loan waits for F05, so it is kept as a note and stays unreconciled."""
    profiles.require_owner(actor)
    profile, card = profiles.visible_profile(actor, account_id)
    if payer_person_id is None and not (payer_name or "").strip():
        raise Problem("Say who paid: a person in your household list or a name.")
    if not accounts_port.entry_lines_on_account(card.ledger_account_id, [entry_id]):
        raise Problem("That entry isn't on this card.")
    if CardOutsidePayment.objects.filter(entry_id=entry_id).exists():
        raise Conflict("This credit is already recorded as an outside payment.")
    row: CardOutsidePayment = CardOutsidePayment.objects.create(
        profile=profile,
        entry_id=entry_id,
        payer_person_id=payer_person_id,
        payer_name=(payer_name or "").strip() or None,
        treatment=treatment,
        confirmed=confirmed and treatment != CardOutsidePayment.Treatment.LOAN,
        created_by=audit.actor_id,
    )
    record_audit(
        audit,
        "outside_payment",
        "card_outside_payment",
        row.id,
        after={"entry_id": str(entry_id), "treatment": treatment, "confirmed": row.confirmed},
    )
    return row


def outside_json(row: CardOutsidePayment) -> dict[str, object]:
    return {
        "id": str(row.id),
        "entry_id": str(row.entry_id),
        "payer_person_id": str(row.payer_person_id) if row.payer_person_id else None,
        "payer_name": row.payer_name,
        "treatment": row.treatment,
        "confirmed": row.confirmed,
        "note": "A loan is tracked with loans once they are available; until then it stays "
        "unreconciled."
        if row.treatment == "loan"
        else None,
    }
