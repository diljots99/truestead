"""Audit helper: one record per change, in the same transaction (data-model.md "Audit")."""

from __future__ import annotations

from typing import Any

from pfm.audit.application.services import SYSTEM, AuditActor, record_audit

__all__ = ["SYSTEM", "AuditActor", "audit"]


def audit(
    actor: AuditActor,
    action: str,
    object_type: str,
    object_id: Any,
    before: Any = None,
    after: Any = None,
) -> None:
    record_audit(actor, f"properties.{action}", object_type, object_id, before, after)
