"""Add-on cards and who sees them (US7, R9). An add-on's spend is owed on the primary card."""

from __future__ import annotations

import datetime as dt
import re
import uuid
from typing import Any

from django.db import transaction

from pfm.accounts.application import card_port
from pfm.audit.application.services import AuditActor, record_audit
from pfm.cards.application import holders as holder_reports
from pfm.cards.application import profiles
from pfm.cards.application.statements import current_day
from pfm.cards.infrastructure.models import AddOnCard, CardProfile
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import Actor


def _sync_viewers(audit: AuditActor, profile: CardProfile, reason: str) -> None:
    """Add-on holders see the whole card; everyone else keeps what F02 gives them."""
    card_port.set_viewers(
        audit, profile.account_id, holder_reports.add_on_holder_ids(profile), reason
    )


@transaction.atomic
def create(
    actor: Actor,
    audit: AuditActor,
    account_id: uuid.UUID,
    *,
    holder_person_id: uuid.UUID,
    last4: str,
) -> AddOnCard:
    profiles.require_owner(actor)
    profile, _ = profiles.visible_profile(actor, account_id)
    if not re.fullmatch(r"\d{4}", last4):
        raise Problem("Enter the last four digits of the add-on card, and nothing else.")
    if AddOnCard.objects.filter(profile=profile, last4=last4).exists():
        raise Conflict("This card already has an add-on ending in those digits.")
    row: AddOnCard = AddOnCard.objects.create(
        profile=profile, holder_person_id=holder_person_id, last4=last4, created_by=audit.actor_id
    )
    record_audit(audit, "add_on_create", "card_add_on", row.id, after={"last4": last4})
    _sync_viewers(audit, profile, "add-on card holder")
    return row


@transaction.atomic
def close(
    actor: Actor,
    audit: AuditActor,
    account_id: uuid.UUID,
    add_on_id: uuid.UUID,
    on: dt.date | None = None,
) -> AddOnCard:
    profiles.require_owner(actor)
    profile, _ = profiles.visible_profile(actor, account_id)
    row: AddOnCard | None = AddOnCard.objects.filter(id=add_on_id, profile=profile).first()
    if row is None:
        raise NotVisible("No such add-on card.")
    if not row.active:
        raise Conflict("This add-on card is already closed.")
    row.active, row.closed_on = False, on or current_day()
    row.save(update_fields=["active", "closed_on"])
    record_audit(
        audit, "add_on_close", "card_add_on", row.id, after={"closed_on": str(row.closed_on)}
    )
    _sync_viewers(audit, profile, "add-on card closed")
    return row


def add_on_json(row: AddOnCard) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "last4": row.last4,
        "holder_person_id": str(row.holder_person_id),
        "holder_name": card_port.person_name(row.holder_person_id),
        "active": row.active,
        "closed_on": row.closed_on.isoformat() if row.closed_on else None,
    }


def list_json(actor: Actor, account_id: uuid.UUID) -> dict[str, Any]:
    profile, card = profiles.visible_profile(actor, account_id)
    return {
        "add_ons": [
            add_on_json(a) for a in AddOnCard.objects.filter(profile=profile).order_by("last4")
        ],
        "spends_by_holder": holder_reports.spends_by_holder(profile, card),
        "payments_by_payer": holder_reports.payments_by_payer(profile, card),
    }
