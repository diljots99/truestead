"""Insight thresholds: read and change with audit (FR-032)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.problems import Problem
from pfm.insights.infrastructure.models import InsightSettings

DETECTORS = ("new_payee", "duplicate", "category_spike", "fee_spike")


def get() -> InsightSettings:
    row, _ = InsightSettings.objects.get_or_create()
    return row  # type: ignore[no-any-return]


def as_json() -> dict[str, Any]:
    r = get()
    return {
        "new_payee_threshold": str(r.new_payee_threshold),
        "duplicate_window_hours": r.duplicate_window_hours,
        "category_band_percent": r.category_band_percent,
        "category_band_floor": str(r.category_band_floor),
        "fee_band_percent": r.fee_band_percent,
        "min_history_months": r.min_history_months,
        "detectors_enabled": r.detectors_enabled,
    }


@transaction.atomic
def update(changes: dict[str, Any], audit: AuditActor) -> dict[str, Any]:
    row, before = get(), as_json()
    for field in (
        "duplicate_window_hours",
        "category_band_percent",
        "fee_band_percent",
        "min_history_months",
    ):
        if field in changes:
            value = int(changes[field])
            if value < 1:
                raise Problem(f"{field.replace('_', ' ').capitalize()} must be at least 1.")
            setattr(row, field, value)
    for field in ("new_payee_threshold", "category_band_floor"):
        if field in changes:
            value = Decimal(str(changes[field]))  # type: ignore[assignment]
            if value < 0:
                raise Problem(f"{field.replace('_', ' ').capitalize()} can't be negative.")
            setattr(row, field, value)
    if "detectors_enabled" in changes:
        chosen = list(changes["detectors_enabled"])
        if any(d not in DETECTORS for d in chosen):
            raise Problem("Unknown detector.")
        row.detectors_enabled = chosen
    row.save()
    record_audit(audit, "update", "insight_settings", row.pk, before=before, after=as_json())
    return as_json()
