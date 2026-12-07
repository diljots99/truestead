"""Insurance settings (research R19): one row per household."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from pfm.audit.application.services import AuditActor, record_audit
from pfm.identity.application.membership import Actor
from pfm.insurance.application import access, errors, seed
from pfm.insurance.infrastructure.models import InsuranceSettings


def get() -> InsuranceSettings:
    row = InsuranceSettings.objects.first()
    if row is None:
        seed.seed_household()
        row = InsuranceSettings.objects.get()
    return row  # type: ignore[no-any-return]


def to_json(row: InsuranceSettings) -> dict[str, Any]:
    return {
        "renewal_reminder_days": row.renewal_reminder_days,
        "urgent_days_before_grace_end": row.urgent_days_before_grace_end,
        "stale_value_months": row.stale_value_months,
        "match_tolerance_amount": str(row.match_tolerance_amount),
        "match_window_days": row.match_window_days,
        "share_coverage_view_with_members": row.share_coverage_view_with_members,
        "default_grace_days_by_type": row.default_grace_days_by_type,
    }


def update(actor: Actor, audit: AuditActor, data: dict[str, Any]) -> InsuranceSettings:
    access.require_owner(actor)
    row = get()
    before = to_json(row)
    days = data.get("renewal_reminder_days")
    if days is not None:
        if not isinstance(days, list) or not all(isinstance(d, int) and 0 < d <= 365 for d in days):
            raise errors.Invalid("Reminder days are whole numbers of days, such as 30 and 7.")
        row.renewal_reminder_days = sorted(set(days), reverse=True)
    for name, low, high in (
        ("urgent_days_before_grace_end", 1, 60),
        ("stale_value_months", 1, 60),
        ("match_window_days", 0, 60),
    ):
        if name in data:
            value = data[name]
            if not isinstance(value, int) or not low <= value <= high:
                raise errors.Invalid(
                    f"{name.replace('_', ' ').capitalize()} must be between {low} and {high}."
                )
            setattr(row, name, value)
    if "match_tolerance_amount" in data:
        try:
            tolerance = Decimal(str(data["match_tolerance_amount"]))
        except InvalidOperation as exc:
            raise errors.Invalid("The matching tolerance must be an amount.") from exc
        if tolerance < 0:
            raise errors.Invalid("The matching tolerance cannot be negative.")
        row.match_tolerance_amount = tolerance
    if "share_coverage_view_with_members" in data:
        row.share_coverage_view_with_members = bool(data["share_coverage_view_with_members"])
    if "default_grace_days_by_type" in data:
        grace = data["default_grace_days_by_type"]
        if not isinstance(grace, dict) or not all(
            isinstance(v, int) and v >= 0 for v in grace.values()
        ):
            raise errors.Invalid("Default grace days are whole numbers per policy type.")
        row.default_grace_days_by_type = grace
    row.save()
    record_audit(audit, "update", "insurance_settings", row.id, before=before, after=to_json(row))
    return row
