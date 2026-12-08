"""Budget alerts: evaluate after postings and tags, one alert per crossing (research R16, R21)."""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.db import transaction

from pfm.budgets.application import overview
from pfm.budgets.domain import alerts as machine
from pfm.budgets.domain import periods as p
from pfm.budgets.infrastructure.models import Budget, BudgetAlert, BudgetAlertState
from pfm.common import events
from pfm.common.clock import get_clock, household_today
from pfm.common.money import Money
from pfm.common.problems import NotVisible
from pfm.identity.application.membership import Actor
from pfm.ledger.application.events import CategoryTagged, EntriesPosted
from pfm.ledger.infrastructure.models import Category


@dataclass(frozen=True)
class BudgetThresholdCrossed:
    """Published for F10 (reminders): a budget crossed its warning or over-budget threshold."""

    tenant_id: uuid.UUID
    budget_id: uuid.UUID
    threshold: str
    actual: str
    amount: str


def message(category: str, threshold: str, actual: Decimal, amount: Decimal, pct: int) -> str:
    plan = Money(amount, "INR").as_string()
    if threshold == "over":
        spent = Money(actual, "INR").as_string()
        return f"{category} is over budget: {spent} spent against a plan of {plan}."
    spent = Money(actual, "INR").as_string()
    return f"{category} has reached {pct}% of its budget: {spent} of {plan}."


def evaluate(today: dt.date | None = None) -> list[BudgetAlert]:
    """Check this month's and this year's budgets for the household. Past periods raise nothing."""
    today = today or household_today()
    fired: list[BudgetAlert] = []
    names = {c.id: c.name for c in Category.objects.all()}
    for b in Budget.objects.filter(alerts_enabled=True):
        if p.period_start(b.period_kind, today) != b.period_start:
            continue
        actual = overview.actuals_for(b)
        from pfm.budgets.domain.rollup import Node, rolled_actuals

        tree = [Node(c.id, c.parent_id) for c in Category.objects.all()]
        value = rolled_actuals(tree, actual).get(b.category_id, Decimal(0))
        state, _ = BudgetAlertState.objects.get_or_create(budget=b)
        step = machine.step(state.state, value, b.amount, b.warn_percent, b.over_percent)
        if step.state != state.state:
            state.state = step.state
            state.save()
        if step.fire:
            pct = b.over_percent if step.fire == "over" else b.warn_percent
            alert = BudgetAlert.objects.create(
                budget=b,
                threshold=step.fire,
                actual=value,
                amount=b.amount,
                message=message(
                    names.get(b.category_id, "This category"), step.fire, value, b.amount, pct
                ),
            )
            events.publish(
                BudgetThresholdCrossed(b.tenant_id, b.id, step.fire, str(value), str(b.amount))
            )
            fired.append(alert)
    return fired


def _schedule(event: Any) -> None:
    transaction.on_commit(lambda: _run(event.tenant_id))


def _run(tenant_id: uuid.UUID) -> None:
    from pfm.budgets.infrastructure.tasks import evaluate_budget_alerts

    try:
        evaluate_budget_alerts.delay(str(tenant_id))
    except Exception:
        return


def on_entries_posted(event: EntriesPosted) -> None:
    on_entries_posted_batch([event])


def on_entries_posted_batch(batch: list[EntriesPosted]) -> None:
    _schedule(batch[0])


def on_category_tagged(event: CategoryTagged) -> None:
    _schedule(event)


def list_alerts(actor: Actor) -> list[dict[str, Any]]:
    from pfm.budgets.application import budgets as svc

    ids = svc.visible(actor).values("id")
    return [
        {
            "id": str(a.id),
            "budget_id": str(a.budget_id),
            "threshold": a.threshold,
            "message": a.message,
            "seen": a.seen_at is not None,
            "created_at": a.created_at.isoformat(),
        }
        for a in BudgetAlert.objects.filter(budget_id__in=ids).order_by("-created_at")
    ]


def mark_seen(actor: Actor, alert_id: uuid.UUID) -> None:
    from pfm.budgets.application import budgets as svc

    alert = BudgetAlert.objects.filter(
        id=alert_id, budget_id__in=svc.visible(actor).values("id")
    ).first()
    if alert is None:
        raise NotVisible("No such alert.")
    if alert.seen_at is None:
        alert.seen_at = get_clock().now()
        alert.save()
