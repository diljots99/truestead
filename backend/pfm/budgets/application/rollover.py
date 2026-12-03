"""Rollover settings and the period-end summary (research R14, R15, FR-025a, FR-025b)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.budgets.domain import periods as p
from pfm.budgets.domain import rollover as chain
from pfm.budgets.infrastructure.models import Budget, PeriodSummaryAck, RolloverRule
from pfm.common.money import Money
from pfm.common.problems import NotVisible
from pfm.identity.application.membership import Actor
from pfm.ledger.application import queries


def mode_at(
    scope: str, owner: uuid.UUID | None, category_id: uuid.UUID | None, start: dt.date
) -> str:
    """The latest rule effective at or before `start`: category rule, then a scope-wide rule."""
    base = RolloverRule.objects.filter(
        scope=scope, owner_person_id=owner, effective_from_period__lte=start
    )
    for cat in (category_id, None):
        row = base.filter(category_id=cat).order_by("-effective_from_period", "-created_at").first()
        if row is not None:
            return row.mode  # type: ignore[no-any-return]
    return "off"


def carry_for(budget: Budget) -> Decimal:
    """Carry into this budget's period, from the chain of earlier consecutive periods."""
    history: list[chain.PeriodFigures] = []
    previous_of: dict[dt.date, dt.date] = {}
    cursor = budget.period_start
    siblings = {
        b.period_start: b
        for b in Budget.objects.filter(
            scope=budget.scope,
            owner_person_id=budget.owner_person_id,
            category_id=budget.category_id,
            period_kind=budget.period_kind,
            period_start__lte=budget.period_start,
        )
    }
    while True:
        b = siblings.get(cursor)
        before = p.previous_start(budget.period_kind, cursor)
        previous_of[cursor] = before
        if b is None:
            history.append(chain.PeriodFigures(cursor, None, Decimal(0), False))
            break
        actual = queries.category_actuals(
            cursor, p.period_end(budget.period_kind, cursor), {budget.category_id}
        ).get(budget.category_id, Decimal(0))
        history.append(
            chain.PeriodFigures(
                cursor,
                b.amount,
                actual,
                mode_at(b.scope, b.owner_person_id, b.category_id, cursor) == "on",
            )
        )
        cursor = before
    return chain.carry_in(history, previous_of).get(budget.period_start, Decimal(0))


@transaction.atomic
def set_rollover(
    actor: Actor,
    *,
    scope: str,
    category_id: uuid.UUID | None,
    mode: str,
    today: dt.date,
    audit: AuditActor,
) -> RolloverRule:
    """Applies from the next period; past periods keep the setting they had (Q10)."""
    if mode not in ("on", "off"):
        raise NotVisible("Mode is on or off.")
    if scope == "household" and not actor.is_owner:
        raise NotVisible("Only the owner changes household rollover.")
    owner = actor.person_id if scope == "personal" else None
    effective = p.next_start(p.MONTH, p.period_start(p.MONTH, today))
    rule = RolloverRule.objects.create(
        scope=scope,
        owner_person_id=owner,
        category_id=category_id,
        mode=mode,
        effective_from_period=effective,
        created_by=str(actor.user_id),
    )
    record_audit(
        audit,
        "update",
        "rollover_rule",
        rule.id,
        after={"mode": mode, "from": effective.isoformat()},
    )
    return rule  # type: ignore[no-any-return]


def rules_json(actor: Actor) -> list[dict[str, Any]]:
    qs = (
        RolloverRule.objects.filter(scope="household")
        if actor.is_owner
        else RolloverRule.objects.filter(owner_person_id=actor.person_id)
    )
    return [
        {
            "id": str(r.id),
            "scope": r.scope,
            "category_id": str(r.category_id) if r.category_id else None,
            "mode": r.mode,
            "effective_from_period": r.effective_from_period.isoformat(),
        }
        for r in qs.order_by("effective_from_period", "created_at")
    ]


def period_summary(actor: Actor, *, period_start: dt.date, today: dt.date) -> dict[str, Any]:
    """Under, over and carried-forward figures for a finished month, once acknowledged hidden."""
    from pfm.budgets.application import budgets as svc

    end = p.period_end(p.MONTH, period_start)
    ack = PeriodSummaryAck.objects.filter(
        period_start=period_start, acknowledged_by=actor.person_id
    ).exists()
    rows = []
    for b in svc.visible(actor).filter(period_kind="month", period_start=period_start):
        actual = queries.category_actuals(period_start, end, {b.category_id}).get(
            b.category_id, Decimal(0)
        )
        carry = carry_for(b)
        left = b.amount + carry - actual
        rows.append(
            {
                "budget_id": str(b.id),
                "category_id": str(b.category_id),
                "plan": Money(b.amount, "INR").as_string(),
                "actual": Money(actual, "INR").as_string(),
                "result": "over" if left < 0 else "under",
                "difference": Money(abs(left), "INR").as_string(),
                "carried_forward": Money(left, "INR").as_string()
                if mode_at(b.scope, b.owner_person_id, b.category_id, period_start) == "on"
                else None,
            }
        )
    return {
        "period_start": period_start.isoformat(),
        "ready": end < today,
        "acknowledged": ack,
        "rows": rows,
    }


def acknowledge(actor: Actor, period_start: dt.date) -> None:
    PeriodSummaryAck.objects.get_or_create(
        period_start=period_start,
        acknowledged_by=actor.person_id,
        defaults={
            "scope": "household" if actor.is_owner else "personal",
            "owner_person_id": None if actor.is_owner else actor.person_id,
        },
    )
