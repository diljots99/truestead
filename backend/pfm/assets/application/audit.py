"""Audit helper: one place that records an asset change in the caller's transaction (FR-020)."""

from __future__ import annotations

from typing import Any

from pfm.audit.application.services import AuditActor, record_audit


def record(
    audit: AuditActor,
    action: str,
    object_type: str,
    object_id: Any,
    before: Any = None,
    after: Any = None,
) -> None:
    record_audit(audit, action, object_type, object_id, before=before, after=after)
