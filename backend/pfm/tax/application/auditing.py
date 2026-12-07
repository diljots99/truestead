"""Audit-record writers for tax events. PAN, landlord PAN and amounts never go into before/after."""

from __future__ import annotations

from typing import Any

from pfm.audit.application.services import AuditActor, record_audit

SAFE_KEYS = {
    "id",
    "financial_year",
    "assessment_year",
    "version",
    "status",
    "kind",
    "person_id",
    "decision",
    "section",
    "state",
    "content_hash",
    "pan_mode",
    "count",
}


def _safe(data: dict[str, Any] | None) -> dict[str, Any] | None:
    if data is None:
        return None
    return {k: v for k, v in data.items() if k in SAFE_KEYS}


def write(
    actor: AuditActor,
    action: str,
    object_type: str,
    object_id: Any,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
) -> None:
    """`action` is one of tax.approval, tax.snapshot, tax.import, tax.classification,
    tax.export, tax.refresh and the like."""
    record_audit(actor, action, object_type, object_id, _safe(before), _safe(after))
