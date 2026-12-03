"""Household obligation settings: automatic matching or proposals only (OQ-2, FR-005)."""

from __future__ import annotations

from pfm.audit.application.services import AuditActor
from pfm.common.problems import Problem
from pfm.obligations.application import audit_events as ae
from pfm.obligations.infrastructure.models import HouseholdObligationSettings

MODES = ("auto_fixed_single", "proposals_only")


def get_mode() -> str:
    row = HouseholdObligationSettings.objects.first()
    return row.auto_match_mode if row else "auto_fixed_single"


def set_mode(audit: AuditActor, mode: str) -> str:
    if mode not in MODES:
        raise Problem("Choose automatic matching or proposals only.", code="invalid_mode")
    row, _ = HouseholdObligationSettings.objects.get_or_create(defaults={"auto_match_mode": mode})
    before = row.auto_match_mode
    row.auto_match_mode = mode
    row.save()
    ae.audit(
        ae.SETTINGS_CHANGED, "obligation_settings", row.id, {"mode": before}, {"mode": mode}, audit
    )
    return mode
