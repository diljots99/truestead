"""Audit vocabulary for obligations (research R16, FR-030). Identifiers are masked by the audit
module; consumer and mandate numbers are never put in a snapshot at all."""

from __future__ import annotations

from typing import Any

from pfm.audit.application.services import SYSTEM, AuditActor, record_audit

OBLIGATION_CREATED = "obligation.created"
OBLIGATION_UPDATED = "obligation.updated"
OBLIGATION_ENDED = "obligation.ended"
OBLIGATION_MERGED = "obligation.merged"
OCCURRENCE_SKIPPED = "occurrence.skipped"
OCCURRENCE_WAIVED = "occurrence.waived"
OCCURRENCE_RESTORED = "occurrence.restored"
BILL_RECORDED = "bill.recorded"
MATCH_CREATED = "match.created"
MATCH_VOIDED = "match.voided"
COVERAGE_CREATED = "coverage.created"
COVERAGE_VOIDED = "coverage.voided"
MANDATE_CHANGED = "mandate.changed"
SUBSCRIPTION_CHANGED = "subscription.changed"
SETTINGS_CHANGED = "obligation_settings.changed"
RULE_CHANGED = "reminder_rule.changed"
CONNECTOR_PROPOSED = "connector.proposed"
CONNECTOR_CONFIRMED = "connector.confirmed"
CONNECTOR_REJECTED = "connector.rejected"


def audit(
    action: str,
    object_type: str,
    object_id: Any,
    before: Any = None,
    after: Any = None,
    actor: AuditActor = SYSTEM,
) -> None:
    record_audit(actor, action, object_type, object_id, before, after)
