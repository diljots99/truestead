"""Rule CRUD, enable and disable, soft delete and reordering (FR-016, Q3)."""

from __future__ import annotations

import uuid
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.categorisation.application import settings
from pfm.categorisation.domain import matching, splits
from pfm.categorisation.infrastructure.models import CategorisationRule
from pfm.common.clock import get_clock
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.ledger.infrastructure.models import Category


class InvalidRule(Problem):
    code = "invalid_rule"
    title = "That rule doesn't work"


def _validated(data: dict[str, Any]) -> dict[str, Any]:
    try:
        conditions = matching.validate(data.get("conditions"))
        parts = data.get("split_parts")
        if parts:
            splits.validate_parts(parts)
    except (matching.InvalidConditions, splits.InvalidSplit) as exc:
        raise InvalidRule(str(exc)) from exc
    category_id = data.get("category_id")
    if not parts and not category_id:
        raise InvalidRule("Pick the category this rule gives.")
    if category_id:
        _check_category(uuid.UUID(str(category_id)), conditions)
    return {"conditions": conditions, "split_parts": parts or None, "category_id": category_id}


def _check_category(category_id: uuid.UUID, conditions: list[dict[str, Any]]) -> None:
    category = Category.objects.filter(id=category_id).first()
    if category is None or not category.active:
        raise InvalidRule("Pick an active category.")
    direction = next((c["value"] for c in conditions if c["kind"] == "direction_is"), None)
    wanted = {"debit": "expense", "credit": "income"}.get(direction or "")
    if wanted and category.kind != wanted:
        raise InvalidRule(f"A {direction} line takes an {wanted} category.")


def default_name(conditions: list[dict[str, Any]]) -> str:
    first = conditions[0]
    return f"{first['kind'].replace('_', ' ').capitalize()} {first.get('value', '')}".strip()


def snapshot(rule: CategorisationRule) -> dict[str, Any]:
    return {
        "name": rule.name,
        "conditions": rule.conditions,
        "category_id": str(rule.category_id) if rule.category_id else None,
        "enabled": rule.enabled,
        "pinned_rank": rule.pinned_rank,
    }


def as_json(rule: CategorisationRule) -> dict[str, Any]:
    return {
        "id": str(rule.id),
        **snapshot(rule),
        "split_parts": rule.split_parts,
        "specificity": rule.specificity,
        "origin": rule.origin,
        "conflict_flag": rule.conflict_flag,
        "usage_count": rule.usage_count,
    }


def get_rule(rule_id: uuid.UUID) -> CategorisationRule:
    rule = CategorisationRule.objects.filter(id=rule_id, deleted_at__isnull=True).first()
    if rule is None:
        raise NotVisible("No such rule.")
    return rule  # type: ignore[no-any-return]


def list_rules() -> list[CategorisationRule]:
    return list(
        CategorisationRule.objects.filter(deleted_at__isnull=True).order_by(
            "pinned_rank", "-specificity", "name"
        )
    )


@transaction.atomic
def create(
    data: dict[str, Any], audit: AuditActor, origin: str = "owner", **extra: Any
) -> CategorisationRule:
    clean = _validated(data)
    rule = CategorisationRule.objects.create(
        name=data.get("name") or default_name(clean["conditions"]),
        conditions=clean["conditions"],
        category_id=clean["category_id"],
        split_parts=clean["split_parts"],
        specificity=matching.specificity(clean["conditions"]),
        origin=origin,
        created_by=audit.actor_id,
        **extra,
    )
    settings.bump_version()
    record_audit(audit, "create", "categorisation_rule", rule.id, after=snapshot(rule))
    return rule  # type: ignore[no-any-return]


@transaction.atomic
def update(
    rule: CategorisationRule, changes: dict[str, Any], audit: AuditActor
) -> CategorisationRule:
    before = snapshot(rule)
    merged = {
        "conditions": changes.get("conditions", rule.conditions),
        "category_id": changes.get("category_id", rule.category_id),
        "split_parts": changes.get("split_parts", rule.split_parts),
    }
    clean = _validated(merged)
    rule.conditions, rule.split_parts = clean["conditions"], clean["split_parts"]
    rule.category_id = clean["category_id"]
    rule.specificity = matching.specificity(clean["conditions"])
    if "name" in changes:
        rule.name = changes["name"]
    if "enabled" in changes:
        rule.enabled = bool(changes["enabled"])
    rule.save()
    settings.bump_version()
    action = "enable" if changes.get("enabled") and not before["enabled"] else "update"
    if "enabled" in changes and not rule.enabled and before["enabled"]:
        action = "disable"
    record_audit(audit, action, "categorisation_rule", rule.id, before=before, after=snapshot(rule))
    return rule


@transaction.atomic
def delete(rule: CategorisationRule, audit: AuditActor) -> None:
    rule.deleted_at = get_clock().now()
    rule.enabled = False
    rule.pinned_rank = None
    rule.save()
    settings.bump_version()
    record_audit(audit, "delete", "categorisation_rule", rule.id, before=snapshot(rule))


@transaction.atomic
def reorder(ordered_ids: list[uuid.UUID], audit: AuditActor) -> list[CategorisationRule]:
    """Pin the given rules in this order (rank 1 first); everything else stays unpinned."""
    if len(set(ordered_ids)) != len(ordered_ids):
        raise Conflict("A rule appears twice in the order.")
    rules = {
        r.id: r
        for r in CategorisationRule.objects.filter(id__in=ordered_ids, deleted_at__isnull=True)
    }
    if len(rules) != len(ordered_ids):
        raise NotVisible("No such rule.")
    CategorisationRule.objects.update(pinned_rank=None)
    for rank, rule_id in enumerate(ordered_ids, start=1):
        CategorisationRule.objects.filter(id=rule_id).update(pinned_rank=rank)
    settings.bump_version()
    record_audit(
        audit,
        "reorder",
        "categorisation_rule",
        ordered_ids[0] if ordered_ids else uuid.UUID(int=0),
        after={"order": [str(i) for i in ordered_ids]},
    )
    return [CategorisationRule.objects.get(id=i) for i in ordered_ids]
