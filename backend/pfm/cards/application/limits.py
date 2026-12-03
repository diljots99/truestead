"""Credit limit history (FR-010): effective-dated, append-only, unknown allowed."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.cards.application import fmt, profiles
from pfm.cards.domain import utilisation
from pfm.cards.infrastructure.models import CardLimitVersion, CardProfile
from pfm.common.problems import Problem
from pfm.identity.application.membership import Actor


def versions(profile: CardProfile) -> list[CardLimitVersion]:
    return list(profile.limits.order_by("effective_from"))


def limit_on(profile: CardProfile, day: dt.date) -> Decimal | None:
    return utilisation.limit_on(
        [(v.effective_from, v.limit_amount) for v in versions(profile)], day
    )


def add_version(
    audit: AuditActor,
    profile: CardProfile,
    effective_from: dt.date,
    amount: Decimal | None,
    source: str,
    document_id: uuid.UUID | None = None,
) -> CardLimitVersion:
    """Add a version. The same day replaces nothing: a second change on one date is refused."""
    if amount is not None and amount < 0:
        raise Problem("The credit limit must be zero or more.")
    if profile.limits.filter(effective_from=effective_from).exists():
        raise Problem("There is already a limit from that date. Choose a later date.")
    row: CardLimitVersion = CardLimitVersion.objects.create(
        profile=profile,
        effective_from=effective_from,
        limit_amount=amount,
        source=source,
        document_id=document_id,
        created_by=audit.actor_id,
    )
    record_audit(
        audit,
        "card_limit_change",
        "card_profile",
        profile.id,
        after={
            "effective_from": str(effective_from),
            "limit": str(amount) if amount is not None else None,
            "source": source,
        },
    )
    return row


@transaction.atomic
def set_limit(
    actor: Actor,
    audit: AuditActor,
    account_id: uuid.UUID,
    effective_from: dt.date,
    amount: Decimal | None,
) -> CardLimitVersion:
    profiles.require_owner(actor)
    profile, _ = profiles.visible_profile(actor, account_id)
    return add_version(audit, profile, effective_from, amount, CardLimitVersion.Source.OWNER)


def limit_json(v: CardLimitVersion, currency: str) -> dict[str, object]:
    return {
        "id": str(v.id),
        "effective_from": v.effective_from.isoformat(),
        "limit": None if v.limit_amount is None else fmt.money(v.limit_amount, currency),
        "source": v.source,
        "document_id": str(v.document_id) if v.document_id else None,
    }
