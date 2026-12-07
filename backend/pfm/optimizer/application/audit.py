"""Audit events of the optimizer (data-model.md "Audit"), recorded in the caller's transaction."""

from __future__ import annotations

from typing import Any

from pfm.audit.application.services import AuditActor, record_audit

TAX_INPUT_CHANGED = "optimizer.tax_input.changed"
SETTINGS_CHANGED = "optimizer.settings.changed"
ANALYSIS_SAVED = "optimizer.analysis.saved"
ANALYSIS_DELETED = "optimizer.analysis.deleted"
ANALYSIS_RESTORED = "optimizer.analysis.restored"
PLAN_CREATED = "optimizer.plan.created"
PLAN_ITEM_EDITED = "optimizer.plan.item_edited"
PLAN_STATUS_CHANGED = "optimizer.plan.status_changed"
PLAN_REMINDERS_TOGGLED = "optimizer.plan.reminders_toggled"


def audit(
    actor: AuditActor,
    action: str,
    object_type: str,
    object_id: Any,
    before: Any = None,
    after: Any = None,
) -> None:
    record_audit(actor, action, object_type, object_id, before, after)
