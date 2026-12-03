"""Audit vocabulary for notifications (research R16, FR-030). Addresses are never recorded."""

from __future__ import annotations

from typing import Any

from pfm.audit.application.services import SYSTEM, AuditActor, record_audit

CHANNEL_ENABLED = "notification.channel_enabled"
CHANNEL_DISABLED = "notification.channel_disabled"
CHANNEL_ADDRESS_CHANGED = "notification.channel_address_changed"
CHANNEL_VERIFIED = "notification.channel_verified"
CHANNEL_PREFERENCE_CHANGED = "notification.preference_changed"
QUIET_HOURS_CHANGED = "notification.quiet_hours_changed"
CHANNEL_FAILING = "notification.channel_failing"
PROVIDER_CAP_REACHED = "notification.provider_cap_reached"


def audit(
    action: str,
    object_id: Any,
    before: Any = None,
    after: Any = None,
    actor: AuditActor = SYSTEM,
) -> None:
    record_audit(actor, action, "notification_channel", object_id, before, after)
