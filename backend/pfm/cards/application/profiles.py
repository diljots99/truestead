"""Card profile lookups and changes."""

from __future__ import annotations

import uuid
from decimal import Decimal

from django.db import transaction

from pfm.accounts.application import card_port
from pfm.audit.application.services import AuditActor, record_audit
from pfm.cards.application.errors import OwnerOnly
from pfm.cards.infrastructure.models import CardProfile
from pfm.common.problems import NotVisible, Problem
from pfm.identity.application.membership import Actor


def profile_for(account_id: uuid.UUID) -> CardProfile:
    profile: CardProfile | None = CardProfile.objects.filter(account_id=account_id).first()
    if profile is None:
        raise NotVisible("No such credit card.")
    return profile


def require_owner(actor: Actor) -> None:
    if not actor.is_owner:
        raise OwnerOnly("Ask the household owner to change this card.")


def visible_profile(
    actor: Actor, account_id: uuid.UUID
) -> tuple[CardProfile, card_port.CardAccount]:
    """The profile and F02 account of a card this person may see."""
    account = card_port.get_card(actor, account_id)
    return profile_for(account_id), account


@transaction.atomic
def update_profile(
    actor: Actor,
    audit: AuditActor,
    account_id: uuid.UUID,
    changes: dict[str, object],
) -> CardProfile:
    """Variant and the owner's value per reward point (estimate only)."""
    require_owner(actor)
    profile, _ = visible_profile(actor, account_id)
    before: dict[str, object] = {}
    after: dict[str, object] = {}
    if "variant" in changes:
        before["variant"], after["variant"] = profile.variant, changes["variant"]
        profile.variant = changes["variant"] or None  # type: ignore[assignment]
    if "point_value" in changes:
        value = changes["point_value"]
        if value is not None and Decimal(str(value)) < 0:
            raise Problem("The value of a point can't be negative.")
        before["point_value"] = (
            str(profile.point_value) if profile.point_value is not None else None
        )
        after["point_value"] = str(value) if value is not None else None
        profile.point_value = Decimal(str(value)) if value is not None else None
    profile.save()
    if after:
        record_audit(audit, "update", "card_profile", profile.id, before=before, after=after)
    return profile
