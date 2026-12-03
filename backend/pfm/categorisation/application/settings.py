"""Household categorisation settings and the rule-set version (research R3)."""

from __future__ import annotations

from typing import Any

from django.db import transaction
from django.db.models import F

from pfm.audit.application.services import AuditActor, record_audit
from pfm.categorisation.application import starter
from pfm.categorisation.infrastructure.models import CategorisationSettings, StarterRuleOverride
from pfm.common.problems import NotVisible


def get() -> CategorisationSettings:
    row, _ = CategorisationSettings.objects.get_or_create()
    return row  # type: ignore[no-any-return]


def ruleset_version() -> int:
    return get().ruleset_version


def bump_version() -> None:
    get()
    CategorisationSettings.objects.update(ruleset_version=F("ruleset_version") + 1)


def as_json() -> dict[str, Any]:
    row = get()
    return {
        "auto_apply_high": row.auto_apply_high,
        "starter_rules_enabled": row.starter_rules_enabled,
        "ruleset_version": row.ruleset_version,
    }


@transaction.atomic
def update(changes: dict[str, Any], audit: AuditActor) -> dict[str, Any]:
    row = get()
    before = as_json()
    for field in ("auto_apply_high", "starter_rules_enabled"):
        if field in changes:
            setattr(row, field, bool(changes[field]))
    row.save()
    bump_version()
    record_audit(audit, "update", "categorisation_settings", row.pk, before=before, after=as_json())
    return as_json()


@transaction.atomic
def set_starter_rule(key: str, enabled: bool, audit: AuditActor) -> None:
    if key not in {r["key"] for r in starter.starter_rules()}:
        raise NotVisible("No such starter rule.")
    StarterRuleOverride.objects.update_or_create(rule_key=key, defaults={"enabled": enabled})
    bump_version()
    record_audit(
        audit, "update", "starter_rule", row_id(key), after={"key": key, "enabled": enabled}
    )


def row_id(key: str):  # type: ignore[no-untyped-def]
    return starter.rule_id(key)
