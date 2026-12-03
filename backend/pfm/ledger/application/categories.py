"""Categories and category tags (FR-015, FR-016, research R6).

A category is a versioned tag on an income or expense line, never part of the posted entry. A line
with no tag reports under its kind's Uncategorised category and appears in the review list.
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from django.db import transaction
from django.db.models import Max

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.clock import get_clock
from pfm.common.problems import Conflict, Problem
from pfm.ledger.application import periods
from pfm.ledger.infrastructure.models import Category, CategoryTag, JournalLine, LedgerAccount

TEMPLATE_PATH = (
    Path(__file__).resolve().parent.parent
    / "infrastructure"
    / "reference"
    / "category_template_v3.json"
)
UNCATEGORISED_NAME = {"income": "Uncategorised income", "expense": "Uncategorised expense"}
CATEGORY_KINDS = {LedgerAccount.Type.INCOME, LedgerAccount.Type.EXPENSE}


class CategoryMismatch(Problem):
    code = "category_mismatch"
    title = "That category doesn't fit this line"


def load_template() -> dict[str, Any]:
    with TEMPLATE_PATH.open(encoding="utf-8") as handle:
        return json.load(handle)  # type: ignore[no-any-return]


@transaction.atomic
def seed_categories(tenant_id: uuid.UUID) -> None:
    """Copy the shared starter tree into a household. Idempotent (bootstrap step)."""
    template = load_template()
    for kind in ("income", "expense"):
        Category.objects.get_or_create(
            kind=kind, is_uncategorised=True, defaults={"name": UNCATEGORISED_NAME[kind]}
        )
        for node in template[kind]:
            _copy_node(node, kind, None)


def _copy_node(node: dict[str, Any], kind: str, parent: Category | None) -> None:
    """Add a node if the household has none for this template reference (add-only).

    A household's own renames and moves are respected: a node is found by its template reference
    first, so a renamed "Interest" is not created a second time.
    """
    category = Category.objects.filter(kind=kind, template_ref=node["ref"]).first()
    if category is None:
        category, _ = Category.objects.get_or_create(
            kind=kind, parent=parent, name=node["name"], defaults={"template_ref": node["ref"]}
        )
    for child in node.get("children", []):
        _copy_node(child, kind, category)


def uncategorised(kind: str) -> Category:
    category: Category = Category.objects.get(kind=kind, is_uncategorised=True)
    return category


def get_category(category_id: uuid.UUID) -> Category:
    category: Category | None = Category.objects.filter(id=category_id).first()
    if category is None:
        raise CategoryMismatch("No such category.")
    return category


def check_fits(category: Category, account_type: str) -> None:
    if account_type not in CATEGORY_KINDS:
        raise CategoryMismatch("Only income and expense lines carry a category.")
    if category.kind != account_type:
        raise CategoryMismatch(
            f"{category.name} is an {category.kind} category; this line is {account_type}."
        )
    if not category.active:
        raise CategoryMismatch(f"{category.name} is no longer in use. Pick another category.")


def tag_line(
    line: JournalLine, category: Category, *, source: str, actor: AuditActor
) -> CategoryTag:
    """Add the next tag version for a line. Never changes the posted entry (research R6)."""
    check_fits(category, line.ledger_account.type)
    periods.ensure_open(line.entry.entry_date)
    latest = CategoryTag.objects.filter(line=line).aggregate(v=Max("version"))["v"] or 0
    tag: CategoryTag = CategoryTag.objects.create(
        line=line,
        version=latest + 1,
        category=category,
        source=source,
        recorded_at=get_clock().now(),
        recorded_by=actor.actor_id,
    )
    record_audit(
        actor,
        "tag",
        "journal_line",
        line.id,
        after={"category": str(category.id), "version": tag.version, "source": source},
    )
    return tag


def current_tags(line_ids: list[uuid.UUID]) -> dict[uuid.UUID, CategoryTag]:
    """Latest tag per line."""
    result: dict[uuid.UUID, CategoryTag] = {}
    for tag in (
        CategoryTag.objects.filter(line_id__in=line_ids)
        .select_related("category")
        .order_by("version")
    ):
        result[tag.line_id] = tag
    return result


# ---------------------------------------------------------------- category management (owner)
def snapshot(category: Category) -> dict[str, Any]:
    return {
        "name": category.name,
        "kind": category.kind,
        "active": category.active,
        "parent_id": str(category.parent_id) if category.parent_id else None,
    }


def _check_parent(
    parent_id: uuid.UUID | None, kind: str, self_id: uuid.UUID | None = None
) -> Category | None:
    if parent_id is None:
        return None
    parent: Category | None = Category.objects.filter(id=parent_id).first()
    if parent is None or parent.kind != kind:
        raise Conflict("A parent category must exist and be of the same kind.")
    node: Category | None = parent
    while node is not None:  # no cycles
        if node.id == self_id:
            raise Conflict("A category cannot be moved under itself.")
        node = node.parent
    return parent


def _check_unique(
    name: str, parent: Category | None, kind: str, exclude: uuid.UUID | None = None
) -> None:
    siblings = Category.objects.filter(kind=kind, parent=parent, name__iexact=name)
    if exclude is not None:
        siblings = siblings.exclude(id=exclude)
    if siblings.exists():
        raise Conflict(f"There is already a category called {name} here.")


@transaction.atomic
def create_category(
    name: str, kind: str, parent_id: uuid.UUID | None, actor: AuditActor
) -> Category:
    parent = _check_parent(parent_id, kind)
    _check_unique(name, parent, kind)
    category: Category = Category.objects.create(name=name, kind=kind, parent=parent)
    record_audit(actor, "create", "category", category.id, after=snapshot(category))
    return category


@transaction.atomic
def update_category(category: Category, changes: dict[str, Any], actor: AuditActor) -> Category:
    before = snapshot(category)
    if "parent_id" in changes:
        category.parent = _check_parent(changes["parent_id"], category.kind, category.id)
    if "name" in changes:
        category.name = changes["name"]
    _check_unique(category.name, category.parent, category.kind, exclude=category.id)
    if "active" in changes:
        if category.is_uncategorised and not changes["active"]:
            raise Conflict("Uncategorised can't be switched off: untagged lines report there.")
        category.active = changes["active"]
    category.save()
    action = "deactivate" if before["active"] and not category.active else "update"
    record_audit(actor, action, "category", category.id, before=before, after=snapshot(category))
    return category
