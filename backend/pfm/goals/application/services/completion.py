# mypy: disable-error-code="no-any-return"
"""Achievement, spending and abandoning (US4, R11, R12, FR-016, FR-017).

Achievement is detected by `evaluate_goal` (event, earmark and source changes, nightly sweep) and
never reverts when value later falls. Spent and abandoned run in one transaction: earmarks are
released, sources ended, spend links and the immutable outcome written. No money moves.
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal, InvalidOperation
from typing import Any

from django.db import transaction

from pfm.common import events
from pfm.common.problems import Conflict
from pfm.common.tenancy import current_tenant_id
from pfm.goals.application import audit as audit_log
from pfm.goals.application import events as goal_events
from pfm.goals.application import ports as p
from pfm.goals.application.context import Caller, today
from pfm.goals.application.errors import GoalNotFound, NotAllowed, Problem
from pfm.goals.application.services import earmarks, figures, sources
from pfm.goals.application.services import goals as goal_service
from pfm.goals.domain import policy
from pfm.goals.domain.types import ZERO
from pfm.goals.infrastructure import models as m


def audience(goal: m.Goal) -> list[uuid.UUID]:
    """Who hears about a goal: its personal owner, or the household owner via its creator."""
    return [goal.owner_person_id or goal.created_by_person_id]


def evaluate_goal(goal_id: uuid.UUID, day: dt.date | None = None) -> bool:
    """Mark the goal achieved if counted progress reaches the target. True when it just did."""
    goal = m.Goal.objects.filter(id=goal_id).first()
    if goal is None or goal.status != "active":
        return False
    day = day or today()
    sources.reconcile(goal, day)
    fig = figures.figures_for([goal], day)[goal.id]
    target = fig.target.effective
    if target is None or target <= ZERO or fig.progress.total < target:
        return False
    with transaction.atomic():
        locked = m.Goal.objects.select_for_update().get(id=goal.id)
        if locked.status != "active":  # pragma: no cover - lost a race with another evaluation
            return False
        locked.status = "achieved"
        locked.achieved_on = day
        locked.version += 1
        locked.save()
        audit_log.audit(
            audit_log.SYSTEM,
            "achieved",
            "goal",
            locked.id,
            before={"status": "active"},
            after={"status": "achieved", "achieved_on": day.isoformat()},
        )
        events.publish(goal_events.GoalAchieved(current_tenant_id(), locked.id, day))
    p.current().notifier.notify(audience(goal), "goal_achieved", goal.id, goal.name)
    return True


def evaluate_all(day: dt.date | None = None) -> int:
    """The nightly sweep: every active goal, which also covers market-value changes."""
    done = 0
    for goal in m.Goal.objects.filter(status="active"):
        done += int(evaluate_goal(goal.id, day))
    return done


def _decimal(raw: Any) -> Decimal:
    try:
        value = Decimal(str(raw))
    except (InvalidOperation, ValueError) as exc:
        raise Problem("The amount must be a number like 50000.00.") from exc
    if not value.is_finite() or value <= 0:
        raise Problem("The amount must be more than zero.")
    return value


def _source_summary(fig: figures.GoalFigures) -> list[dict[str, Any]]:
    return [
        {
            "source_type": f.kind,
            "source_id": str(f.ref_id),
            "name": f.label,
            "last4": f.last4,
            "counted": None if f.counted is None else f"{f.counted:f}",
            "earmark_amount": None if f.earmark_amount is None else f"{f.earmark_amount:f}",
        }
        for f in fig.sources
    ]


def _close(
    caller: Caller, goal: m.Goal, kind: str, day: dt.date, spend_total: Decimal | None
) -> m.GoalOutcome:
    fig = figures.figures_for([goal], day)[goal.id]
    summary = _source_summary(fig)
    for earmark in m.Earmark.objects.filter(goal=goal, ended_on__isnull=True):
        earmarks.release(earmark, caller.audit, day, f"Goal {kind}")
    reason = "goal_spent" if kind == "spent" else "goal_abandoned"
    for source in m.GoalSource.objects.filter(goal=goal, ended_on__isnull=True):
        sources.end_source(source, reason, caller.audit, day, "automatic_end")
    before = goal.status
    outcome = m.GoalOutcome.objects.create(
        goal=goal,
        kind=kind,
        target_amount=fig.target.effective,
        saved_amount=fig.progress.total,
        spent_amount=spend_total,
        achieved_on=goal.achieved_on,
        closed_on=day,
        sources=summary,
        archived_at=_now(),
        created_by=caller.actor_label,
    )
    goal.status = kind
    goal.closed_on = day
    goal.version += 1
    goal.save()
    audit_log.audit(
        caller.audit,
        kind,
        "goal",
        goal.id,
        before={"status": before},
        after={"status": kind, "closed_on": day.isoformat()},
    )
    events.publish(goal_events.GoalClosed(current_tenant_id(), goal.id, kind, day))
    return outcome


def _now() -> dt.datetime:
    from pfm.common.clock import get_clock

    return get_clock().now()


def _manageable_open(caller: Caller, goal_id: uuid.UUID) -> m.Goal:
    goal = goal_service.get_goal(caller, goal_id)
    if not policy.can_manage(goal_service.facts_of(goal), caller.viewer):
        raise NotAllowed("Only the owner of the goal can close it.")
    goal_service.require_open(goal)
    return goal


@transaction.atomic
def spent(
    caller: Caller, goal_id: uuid.UUID, spent_on: dt.date, entries: list[dict[str, Any]]
) -> m.GoalOutcome:
    goal = _manageable_open(caller, goal_id)
    if not entries:
        raise Problem("Pick at least one expense entry that paid for the goal.")
    if spent_on > today():
        raise Problem("The spending date can't be in the future.")
    ids = [uuid.UUID(str(e["entry_id"])) for e in entries]
    if len(set(ids)) != len(ids):
        raise Problem("List each entry once.")
    found = p.current().entries.get_expenses(ids)
    total = ZERO
    for entry in entries:
        entry_id = uuid.UUID(str(entry["entry_id"]))
        expense = found.get(entry_id)
        if expense is None:
            raise Problem("One of those entries is not a posted expense.", code="not_an_expense")
        amount = _decimal(entry["amount"]) if entry.get("amount") is not None else expense.amount
        if amount > expense.amount:
            raise Problem("A linked amount can't be more than the entry's expense total.")
        if m.GoalSpendLink.objects.filter(entry_id=entry_id).exists():
            raise Conflict("That entry already paid for a goal.", code="entry_already_linked")
        m.GoalSpendLink.objects.create(
            goal=goal,
            entry_id=entry_id,
            amount=amount,
            spent_on=spent_on,
            created_by=caller.actor_label,
        )
        total += amount
    return _close(caller, goal, "spent", today(), total)


@transaction.atomic
def abandon(caller: Caller, goal_id: uuid.UUID) -> m.GoalOutcome:
    goal = _manageable_open(caller, goal_id)
    return _close(caller, goal, "abandoned", today(), None)


def outcome_of(caller: Caller, goal_id: uuid.UUID) -> m.GoalOutcome:
    goal = goal_service.get_goal(caller, goal_id)
    outcome = m.GoalOutcome.objects.filter(goal=goal).first()
    if outcome is None:
        raise GoalNotFound("This goal has no archived summary yet.")
    return outcome
