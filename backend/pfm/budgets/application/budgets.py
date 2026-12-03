"""Budget CRUD with audit and permissions (FR-018, FR-018a, FR-025)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from django.db import IntegrityError, transaction
from django.db.models import Q, QuerySet

from pfm.audit.application.services import AuditActor, record_audit
from pfm.budgets.domain import periods as p
from pfm.budgets.infrastructure.models import Budget
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import Actor
from pfm.ledger.infrastructure.models import Category


class InvalidBudget(Problem):
    code = "invalid_budget"
    title = "That budget doesn't work"


def budgets_using(category_id: uuid.UUID) -> list[str]:
    n = Budget.objects.filter(category_id=category_id).count()
    return [f"{n} budget{'s' if n != 1 else ''}"] if n else []


def visible(actor: Actor) -> QuerySet[Budget]:
    """Owner: everything. Member: own personal budgets and shared household ones."""
    qs = Budget.objects.all()
    if actor.is_owner:
        return qs
    return qs.filter(
        Q(scope="personal", owner_person_id=actor.person_id)
        | Q(scope="household", shared_with_members=True)
    )


def get_budget(actor: Actor, budget_id: uuid.UUID) -> Budget:
    budget = visible(actor).filter(id=budget_id).first()
    if budget is None:
        raise NotVisible("No such budget.")
    return budget


def snapshot(b: Budget) -> dict[str, Any]:
    return {
        "scope": b.scope,
        "owner_person_id": str(b.owner_person_id) if b.owner_person_id else None,
        "category_id": str(b.category_id),
        "period_kind": b.period_kind,
        "period_start": b.period_start.isoformat(),
        "amount": str(b.amount),
        "warn_percent": b.warn_percent,
        "over_percent": b.over_percent,
        "alerts_enabled": b.alerts_enabled,
        "shared_with_members": b.shared_with_members,
    }


def as_json(b: Budget) -> dict[str, Any]:
    return {"id": str(b.id), **snapshot(b), "kind": b.kind, "currency": b.currency}


def _can_write(actor: Actor, scope: str, owner_person_id: uuid.UUID | None) -> None:
    if actor.is_owner:
        return
    if scope != "personal" or owner_person_id != actor.person_id:
        raise NotVisible("Members can set only their own personal budgets.")


@transaction.atomic
def create(actor: Actor, data: dict[str, Any], audit: AuditActor) -> Budget:
    scope = data.get("scope", "household")
    if scope not in ("household", "personal"):
        raise InvalidBudget("Scope is household or personal.")
    owner = None
    if scope == "personal":
        raw = data.get("owner_person_id")
        owner = uuid.UUID(str(raw)) if raw else actor.person_id
    _can_write(actor, scope, owner)
    kind_p = data.get("period_kind", "month")
    if kind_p not in p.KINDS:
        raise InvalidBudget("Period is month, fy or year.")
    start = dt.date.fromisoformat(str(data["period_start"]))
    if not p.is_start(kind_p, start):
        raise InvalidBudget(f"A {kind_p} budget starts on {p.period_start(kind_p, start)}.")
    category = Category.objects.filter(id=data.get("category_id")).first()
    if category is None or category.is_uncategorised:
        raise InvalidBudget("Pick a category to budget.")
    if not category.active:
        raise InvalidBudget("That category is no longer in use.")
    amount = Decimal(str(data.get("amount", "-1")))
    if amount < 0:
        raise InvalidBudget("The amount can't be negative.")
    try:
        with transaction.atomic():
            budget = Budget.objects.create(
                scope=scope,
                owner_person_id=owner,
                category_id=category.id,
                kind=category.kind,
                period_kind=kind_p,
                period_start=start,
                amount=amount,
                warn_percent=int(data.get("warn_percent", 80)),
                over_percent=int(data.get("over_percent", 100)),
                alerts_enabled=bool(data.get("alerts_enabled", True)),
                shared_with_members=bool(data.get("shared_with_members", False))
                and scope == "household",
                created_by=audit.actor_id,
            )
    except IntegrityError as exc:
        raise Conflict("There is already a budget for this category and period.") from exc
    record_audit(audit, "create", "budget", budget.id, after=snapshot(budget))
    return budget  # type: ignore[no-any-return]


@transaction.atomic
def update(actor: Actor, budget: Budget, changes: dict[str, Any], audit: AuditActor) -> Budget:
    _can_write(actor, budget.scope, budget.owner_person_id)
    before = snapshot(budget)
    if "amount" in changes:
        amount = Decimal(str(changes["amount"]))
        if amount < 0:
            raise InvalidBudget("The amount can't be negative.")
        budget.amount = amount
    for field in ("warn_percent", "over_percent"):
        if field in changes:
            setattr(budget, field, int(changes[field]))
    if "alerts_enabled" in changes:
        budget.alerts_enabled = bool(changes["alerts_enabled"])
    if "shared_with_members" in changes and budget.scope == "household":
        budget.shared_with_members = bool(changes["shared_with_members"])
    try:
        budget.save()
    except IntegrityError as exc:  # pragma: no cover - thresholds checked by the database
        raise InvalidBudget("Those thresholds don't work.") from exc
    record_audit(audit, "update", "budget", budget.id, before=before, after=snapshot(budget))
    return budget


@transaction.atomic
def delete(actor: Actor, budget: Budget, audit: AuditActor) -> None:
    _can_write(actor, budget.scope, budget.owner_person_id)
    record_audit(audit, "delete", "budget", budget.id, before=snapshot(budget))
    budget.delete()
