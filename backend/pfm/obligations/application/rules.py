"""Reminder rule administration (FR-012): household, per kind and per obligation."""

from __future__ import annotations

from typing import Any

from pfm.audit.application.services import AuditActor
from pfm.common.problems import Problem
from pfm.obligations.application import audit_events as ae
from pfm.obligations.application.dto import KINDS
from pfm.obligations.infrastructure.models import Obligation, ReminderRule

SCOPES = ("household", "kind", "obligation")


def rule_json(r: ReminderRule) -> dict[str, Any]:
    return {
        "scope": r.scope,
        "scope_ref": r.scope_ref,
        "offsets_before": list(r.offsets_before),
        "overdue_offsets_after": list(r.overdue_offsets_after),
        "annual_renewal_days": r.annual_renewal_days,
        "trial_days": r.trial_days,
    }


def listing() -> list[dict[str, Any]]:
    rows = list(ReminderRule.objects.order_by("scope", "scope_ref"))
    if not any(r.scope == "household" for r in rows):  # show the defaults that apply
        rows.insert(0, ReminderRule(scope="household"))
    return [rule_json(r) for r in rows]


def put(audit: AuditActor, d: dict[str, Any]) -> ReminderRule:
    scope, ref = d["scope"], d.get("scope_ref")
    if scope not in SCOPES:
        raise Problem("Choose household, kind or obligation.", code="invalid_scope")
    if scope == "household":
        ref = None
    elif scope == "kind" and ref not in KINDS:
        raise Problem("Choose a kind of bill.", code="invalid_scope")
    elif scope == "obligation" and not Obligation.objects.filter(id=ref).exists():
        raise Problem("No such obligation.", code="invalid_scope")
    before = [r for r in d["offsets_before"]]
    if not all(0 <= o <= 60 for o in before) or not all(
        1 <= o <= 30 for o in d.get("overdue_offsets_after", [1])
    ):
        raise Problem("Reminder days are out of range.", code="invalid_reminder")
    row, _ = ReminderRule.objects.update_or_create(
        scope=scope,
        scope_ref=ref,
        defaults={
            "offsets_before": sorted(set(before), reverse=True),
            "overdue_offsets_after": sorted(set(d.get("overdue_offsets_after", [1]))),
            "annual_renewal_days": d.get("annual_renewal_days"),
            "trial_days": d.get("trial_days"),
        },
    )
    ae.audit(ae.RULE_CHANGED, "reminder_rule", row.id, None, rule_json(row), audit)
    return row  # type: ignore[no-any-return]
