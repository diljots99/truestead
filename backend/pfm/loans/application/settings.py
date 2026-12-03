"""Household loan settings: one row per household (R28)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.problems import Problem
from pfm.identity.application.membership import Actor
from pfm.loans.application.errors import NotYourLoan
from pfm.loans.infrastructure.models import LoanSettings

FIELDS = (
    "soa_match_window_days",
    "rate_change_tolerance_pp",
    "ltv_warning_default_percent",
    "default_interest_method",
    "default_emi_rounding",
    "reminder_lead_days_instalment",
    "reminder_lead_days_target",
)


def get() -> LoanSettings:
    row: LoanSettings | None = LoanSettings.objects.first()
    return row if row is not None else LoanSettings.objects.create()


def settings_json(row: LoanSettings) -> dict[str, Any]:
    return {
        "soa_match_window_days": row.soa_match_window_days,
        "rate_change_tolerance_pp": str(Decimal(row.rate_change_tolerance_pp)),
        "ltv_warning_default_percent": str(Decimal(row.ltv_warning_default_percent)),
        "default_interest_method": row.default_interest_method,
        "default_emi_rounding": row.default_emi_rounding,
        "reminder_lead_days_instalment": row.reminder_lead_days_instalment,
        "reminder_lead_days_target": row.reminder_lead_days_target,
    }


def update(actor: Actor, audit: AuditActor, changes: dict[str, Any]) -> LoanSettings:
    if not actor.is_owner:
        raise NotYourLoan("Ask the household owner to change loan settings.")
    row = get()
    before = settings_json(row)
    for key, value in changes.items():
        if key not in FIELDS:
            continue
        if key == "default_interest_method" and value not in (
            "monthly_reducing",
            "daily_actual_365",
        ):
            raise Problem("Choose monthly reducing or daily balance.")
        if key == "default_emi_rounding" and value not in ("nearest", "up"):
            raise Problem("EMI rounding is nearest or up.")
        if key.endswith("_percent") or key.endswith("_pp"):
            value = Decimal(str(value))
            if not Decimal(0) <= value <= Decimal(100):
                raise Problem("Percentages run from 0 to 100.")
        if (
            key.endswith("_days")
            or key.endswith("_days_instalment")
            or key.endswith("_days_target")
        ):
            if int(value) < 0:
                raise Problem("Days can't be negative.")
            value = int(value)
        setattr(row, key, value)
    row.updated_by = audit.actor_id
    row.save()
    record_audit(
        audit, "change_settings", "loan_settings", row.id, before=before, after=settings_json(row)
    )
    return row
