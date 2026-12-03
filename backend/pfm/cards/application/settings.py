"""Household card settings: one row per household (OQ-9)."""

from __future__ import annotations

from decimal import Decimal

from pfm.audit.application.services import AuditActor, record_audit
from pfm.cards.application import fmt, profiles
from pfm.cards.infrastructure.models import CardSettings
from pfm.common.problems import Problem
from pfm.identity.application.membership import Actor


def get() -> CardSettings:
    row: CardSettings | None = CardSettings.objects.first()
    return row if row is not None else CardSettings.objects.create()


def update(
    actor: Actor, audit: AuditActor, *, utilisation_threshold: Decimal, default_gst_rate: Decimal
) -> CardSettings:
    profiles.require_owner(actor)
    if not Decimal(0) <= utilisation_threshold <= Decimal(100):
        raise Problem("The utilisation threshold is a percentage from 0 to 100.")
    if not Decimal(0) <= default_gst_rate <= Decimal(100):
        raise Problem("The GST rate is a percentage from 0 to 100.")
    row = get()
    before = settings_json(row)
    row.utilisation_threshold = utilisation_threshold
    row.default_gst_rate = default_gst_rate
    row.updated_by = audit.actor_id
    row.save()
    record_audit(audit, "update", "card_settings", row.id, before=before, after=settings_json(row))
    return row


def settings_json(row: CardSettings) -> dict[str, str]:
    return {
        "utilisation_threshold": fmt.amount(row.utilisation_threshold),
        "default_gst_rate": fmt.amount(row.default_gst_rate),
    }
