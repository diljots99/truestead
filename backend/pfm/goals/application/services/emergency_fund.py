# mypy: disable-error-code="no-any-return"
"""The emergency fund: computed target, override, months, month-start snapshots (US2, R8, R9)."""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.db import transaction

from pfm.goals.application import audit as audit_log
from pfm.goals.application import ports as p
from pfm.goals.application.context import Caller
from pfm.goals.application.errors import NotAllowed, Problem
from pfm.goals.application.services import goals as goal_service
from pfm.goals.domain import emergency as rules
from pfm.goals.domain.types import GoalType, month_start
from pfm.goals.infrastructure import models as m

BASIS_ESSENTIAL = "essential_categories"
BASIS_ALL = "all_expense_categories"


@dataclass(frozen=True)
class EmergencyInputs:
    essential_average: Decimal | None
    essential_basis: str | None
    emi_total: Decimal | None
    unknown_reasons: tuple[str, ...]


def read_inputs(as_of: dt.date, window: int = 6) -> EmergencyInputs:
    """Essential spending and EMIs from their providers. Either may be Unknown."""
    ports = p.current()
    reasons: list[str] = []
    essential = ports.essential.monthly_average(window, as_of)
    average: Decimal | None = None
    basis: str | None = None
    if isinstance(essential, p.Unavailable):
        reasons.append(f"essential_spending:{essential.reason}")
    else:
        average = essential.average_monthly
        basis = BASIS_ALL if essential.all_categories_fallback else BASIS_ESSENTIAL
    emi = ports.emi.current_monthly_total(as_of)
    emi_total: Decimal | None = None
    if isinstance(emi, p.Unavailable):
        reasons.append(f"emi:{emi.reason}")
    else:
        emi_total = emi
    return EmergencyInputs(average, basis, emi_total, tuple(reasons))


@dataclass(frozen=True)
class EmergencyView:
    months_multiple: int
    override_target: Decimal | None
    computed_target: Decimal | None
    effective_target: Decimal | None
    inputs: EmergencyInputs


def view_of(goal: m.Goal, as_of: dt.date, inputs: EmergencyInputs | None = None) -> EmergencyView:
    detail = m.GoalEmergencyFund.objects.get(goal=goal)
    read = inputs or read_inputs(as_of, goal_window())
    computed = rules.computed_target(detail.months_multiple, read.essential_average, read.emi_total)
    return EmergencyView(
        detail.months_multiple,
        detail.override_target,
        computed,
        rules.effective_target(computed, detail.override_target),
        read,
    )


def goal_window() -> int:
    from pfm.goals.application.services import assumptions

    return int(assumptions.settings().average_window_months)


def require_emergency(goal: m.Goal) -> None:
    if goal.type != GoalType.EMERGENCY_FUND:
        raise Problem("This goal is not an emergency fund.", code="not_emergency_fund")


@transaction.atomic
def update(caller: Caller, goal_id: uuid.UUID, data: dict[str, Any]) -> m.Goal:
    goal = goal_service.get_manageable(caller, goal_id)
    require_emergency(goal)
    goal_service.require_open(goal)
    detail = m.GoalEmergencyFund.objects.select_for_update().get(goal=goal)
    before = {
        "months_multiple": detail.months_multiple,
        "override_target": None
        if detail.override_target is None
        else f"{detail.override_target:f}",
    }
    if "months_multiple" in data:
        months = int(data["months_multiple"])
        if not 1 <= months <= 36:
            raise Problem("Months of cover must be between 1 and 36.")
        detail.months_multiple = months
    if "override_target" in data:
        raw = data["override_target"]
        if raw is None:
            detail.override_target = None
        else:
            value = Decimal(str(raw))
            if value <= 0:
                raise Problem("The target must be more than zero.")
            detail.override_target = value
    detail.save()
    goal.version += 1
    goal.save()
    after = {
        "months_multiple": detail.months_multiple,
        "override_target": None
        if detail.override_target is None
        else f"{detail.override_target:f}",
    }
    audit_log.audit(
        caller.audit, "emergency_fund_change", "goal", goal.id, before=before, after=after
    )
    return goal


def snapshot_goal(goal: m.Goal, month: dt.date, as_of: dt.date) -> m.EmergencyFundSnapshot | None:
    """Append the month's snapshot once (idempotent on goal and month). None when an input is
    Unknown: nothing is invented, and the next run tries again."""
    if m.EmergencyFundSnapshot.objects.filter(goal=goal, month=month).exists():
        return None
    detail = m.GoalEmergencyFund.objects.get(goal=goal)
    read = read_inputs(as_of, goal_window())
    computed = rules.computed_target(detail.months_multiple, read.essential_average, read.emi_total)
    if computed is None or read.essential_average is None or read.emi_total is None:
        return None
    previous = (
        m.EmergencyFundSnapshot.objects.filter(goal=goal, month__lt=month)
        .order_by("-month")
        .first()
    )
    prior = (
        rules.Inputs(previous.months_multiple, previous.essential_average, previous.emi_total)
        if previous
        else None
    )
    current = rules.Inputs(detail.months_multiple, read.essential_average, read.emi_total)
    return m.EmergencyFundSnapshot.objects.create(
        goal=goal,
        month=month,
        months_multiple=detail.months_multiple,
        essential_average=read.essential_average,
        essential_basis=read.essential_basis or BASIS_ALL,
        emi_total=read.emi_total,
        computed_target=computed,
        cause=rules.cause(prior, current),
    )


def snapshot_all(today: dt.date) -> int:
    """The month-start job: one snapshot per active emergency fund for the month that began."""
    month = month_start(today.year * 12 + today.month - 1)
    made = 0
    for goal in m.Goal.objects.filter(type="emergency_fund", status="active"):
        if snapshot_goal(goal, month, today) is not None:
            made += 1
    return made


def snapshots(caller: Caller, goal_id: uuid.UUID) -> list[m.EmergencyFundSnapshot]:
    goal = goal_service.get_goal(caller, goal_id)
    require_emergency(goal)
    return list(m.EmergencyFundSnapshot.objects.filter(goal=goal).order_by("-month"))


def ensure_can_see(caller: Caller, goal_id: uuid.UUID) -> m.Goal:
    goal = goal_service.get_goal(caller, goal_id)
    require_emergency(goal)
    return goal


__all__ = ["NotAllowed"]
