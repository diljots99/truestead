"""Per-household dashboard setting: days without a statement before an account is stale (R7)."""

from __future__ import annotations

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.problems import Problem
from pfm.networth.domain.freshness import DEFAULT_STALE_AFTER_DAYS
from pfm.networth.infrastructure.models import DashboardSettings


def stale_after_days() -> int:
    row = DashboardSettings.objects.first()
    return row.stale_after_days if row else DEFAULT_STALE_AFTER_DAYS


def update_stale_after_days(days: int, audit: AuditActor) -> int:
    if not 1 <= days <= 365:
        raise Problem("Use a number of days between 1 and 365.")
    row, _ = DashboardSettings.objects.get_or_create(
        defaults={"stale_after_days": DEFAULT_STALE_AFTER_DAYS, "created_by": audit.actor_id}
    )
    before = row.stale_after_days
    row.stale_after_days = days
    row.save()
    record_audit(
        audit,
        "dashboard.settings_changed",
        "dashboard_settings",
        row.id,
        {"stale_after_days": before},
        {"stale_after_days": days},
    )
    return days
