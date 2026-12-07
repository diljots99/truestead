"""Coverage targets and the rules of thumb offered to the owner (FR-016, FR-016a)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.identity.application.membership import Actor
from pfm.insurance.application import access, errors, settings
from pfm.insurance.application.coverage import rule_json
from pfm.insurance.application.ports import get_ports
from pfm.insurance.domain import coverage as rules
from pfm.insurance.infrastructure.models import CoverageRule, CoverageTarget


def list_rules(actor: Actor) -> list[dict[str, Any]]:
    access.require_owner(actor)
    return [rule_json(r) for r in CoverageRule.objects.order_by("cover_type", "label")]


@transaction.atomic
def update_rule(
    actor: Actor, audit: AuditActor, rule_id: uuid.UUID, data: dict[str, Any]
) -> CoverageRule:
    access.require_owner(actor)
    rule = CoverageRule.objects.filter(id=rule_id).first()
    if rule is None:
        raise errors.NotFound("No such rule.")
    before = rule_json(rule)
    for key in ("label", "active"):
        if key in data:
            setattr(rule, key, data[key])
    for key in ("min_value", "max_value"):
        if key in data:
            setattr(rule, key, data[key])
    if rule.min_value > rule.max_value or rule.min_value <= 0:
        raise errors.Invalid("A rule's low value must be above zero and not above its high value.")
    rule.save()
    record_audit(
        audit, "update_rule", "insurance_rule", rule.id, before=before, after=rule_json(rule)
    )
    return rule  # type: ignore[no-any-return]


@transaction.atomic
def create_target(
    actor: Actor, audit: AuditActor, data: dict[str, Any], now: dt.datetime
) -> CoverageTarget:
    access.require_owner(actor)
    parameter: Decimal = data["parameter"]
    rule = None
    if data.get("rule_id"):
        rule = CoverageRule.objects.filter(id=data["rule_id"]).first()
        if rule is None:
            raise errors.NotFound("No such rule.")
        if not rules.within_rule(parameter, rule.min_value, rule.max_value):
            raise errors.Invalid(f"Choose a value between {rule.min_value} and {rule.max_value}.")
    if data["scope"] == "person" and (
        not data.get("person_id") or ports_person(data["person_id"]) is None
    ):
        raise errors.Invalid("Choose a person from this household.")
    target = CoverageTarget.objects.create(
        cover_type=data["cover_type"],
        scope=data["scope"],
        person_id=data.get("person_id") if data["scope"] == "person" else None,
        basis=data["basis"] if rule is None else rule.basis,
        parameter=parameter,
        source="rule_of_thumb" if rule else "owner",
        rule=rule,
        rule_label_snapshot=rule.label if rule else None,
        adopted_at=now,
        created_by=audit.actor_id,
    )
    record_audit(
        audit,
        "create_target",
        "insurance_target",
        target.id,
        after={"type": target.cover_type, "parameter": str(parameter)},
    )
    return target  # type: ignore[no-any-return]


def ports_person(person_id: uuid.UUID) -> object | None:
    return get_ports().people.get_person(person_id)


@transaction.atomic
def retire(
    actor: Actor, audit: AuditActor, target_id: uuid.UUID, now: dt.datetime
) -> CoverageTarget:
    access.require_owner(actor)
    target = CoverageTarget.objects.filter(id=target_id).first()
    if target is None:
        raise errors.NotFound("No such target.")
    if target.retired_at is not None:
        raise errors.Conflict("This target is already retired.")
    target.retired_at = now
    target.save(update_fields=["retired_at"])
    record_audit(audit, "retire_target", "insurance_target", target.id)
    return target  # type: ignore[no-any-return]


__all__ = ["settings"]
