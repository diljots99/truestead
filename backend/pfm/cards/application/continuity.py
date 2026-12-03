"""A replacement card carries on from the old one (R14): an explicit owner action."""

from __future__ import annotations

import uuid

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.cards.application import profiles
from pfm.cards.infrastructure.models import CardCycleVersion, CardProfile
from pfm.common.problems import Conflict, Problem
from pfm.identity.application.membership import Actor


@transaction.atomic
def replace(
    actor: Actor, audit: AuditActor, new_account_id: uuid.UUID, predecessor_account_id: uuid.UUID
) -> CardProfile:
    """Link the new card to the card it replaces; the old card's billing cycle is offered as a
    proposal on the new one (never applied without confirmation)."""
    profiles.require_owner(actor)
    if new_account_id == predecessor_account_id:
        raise Problem("A card can't replace itself.")
    new, _ = profiles.visible_profile(actor, new_account_id)
    old, _ = profiles.visible_profile(actor, predecessor_account_id)
    if new.predecessor_id is not None:
        raise Conflict("This card already replaces another card.")
    new.predecessor = old
    new.save(update_fields=["predecessor"])
    cycle = old.cycles.exclude(status="proposed").order_by("-effective_from").first()
    if cycle is not None and not new.cycles.exists():
        CardCycleVersion.objects.create(
            profile=new,
            effective_from=cycle.effective_from,
            statement_day=cycle.statement_day,
            due_days=cycle.due_days,
            monthly_rate=cycle.monthly_rate,
            gst_rate=cycle.gst_rate,
            status=CardCycleVersion.Status.PROPOSED,
            created_by=audit.actor_id,
        )
    record_audit(
        audit,
        "card_replaced",
        "card_profile",
        new.id,
        after={"predecessor": str(predecessor_account_id)},
    )
    return new
