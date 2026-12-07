# mypy: disable-error-code="no-any-return"
"""Goals: create, edit with a version check, list by visibility, reorder (T034, T100, FR-001)."""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Sequence
from decimal import Decimal, InvalidOperation
from typing import Any

from django.db import transaction
from django.db.models import Max, Q

from pfm.common.problems import Conflict
from pfm.goals.application import audit as audit_log
from pfm.goals.application.context import Caller, today
from pfm.goals.application.errors import (
    GoalClosed,
    GoalNotFound,
    NotAllowed,
    Problem,
    VersionMismatch,
)
from pfm.goals.application.services import assumptions
from pfm.goals.domain import overview as overview_rules
from pfm.goals.domain import policy
from pfm.goals.domain.types import GoalType, Scope, TargetKind
from pfm.goals.infrastructure import models as m

OPEN_STATES = ("active", "achieved")
EDITABLE = {"name", "target_amount", "target_date", "inflation_rate", "planned_monthly", "notes"}


def facts_of(goal: m.Goal) -> policy.GoalFacts:
    return policy.GoalFacts(
        Scope(goal.scope), goal.owner_person_id, goal.created_by_person_id, goal.shared
    )


def has_contribution(goal_id: uuid.UUID, person_id: uuid.UUID) -> bool:
    """Whether the person has ever linked a source or earmarked money for the goal."""
    return (
        m.GoalSource.objects.filter(goal_id=goal_id, linked_by=person_id).exists()
        or m.Earmark.objects.filter(goal_id=goal_id, member_person_id=person_id).exists()
    )


def access_of(caller: Caller, goal: m.Goal) -> policy.Access:
    contributed = (
        not caller.is_owner
        and Scope(goal.scope) is Scope.HOUSEHOLD
        and has_contribution(goal.id, caller.person_id)
    )
    return policy.access(facts_of(goal), caller.viewer, contributed)


def get_goal(caller: Caller, goal_id: uuid.UUID, *, allow_own_only: bool = False) -> m.Goal:
    """The goal if the caller may see it, else 404 (existence is never revealed)."""
    goal = m.Goal.objects.filter(id=goal_id).first()
    if goal is None:
        raise GoalNotFound("We couldn't find that goal.")
    level = access_of(caller, goal)
    if level is policy.Access.NONE or (level is policy.Access.OWN_ONLY and not allow_own_only):
        raise GoalNotFound("We couldn't find that goal.")
    return goal


def get_manageable(caller: Caller, goal_id: uuid.UUID) -> m.Goal:
    goal = get_goal(caller, goal_id)
    if not policy.can_manage(facts_of(goal), caller.viewer):
        raise NotAllowed("Only the household owner can change this goal.")
    return goal


def require_open(goal: m.Goal) -> None:
    if goal.status not in OPEN_STATES:
        raise GoalClosed("This goal is closed. Its summary stays on the History tab.")


def visible_goals(caller: Caller, statuses: Sequence[str] | None = None) -> list[m.Goal]:
    """Goals the caller may see in full, in priority order. Filtered before anything is counted."""
    qs = m.Goal.objects.all()
    qs = qs.filter(status__in=list(statuses)) if statuses else qs.filter(status__in=OPEN_STATES)
    if not caller.is_owner:
        qs = qs.filter(
            Q(scope="personal", owner_person_id=caller.person_id)
            | Q(scope="household", shared=True)
            | Q(scope="household", created_by_person_id=caller.person_id)
        )
    return list(qs.order_by("priority", "created_at", "id"))


def _decimal(raw: Any, name: str, *, positive: bool = False) -> Decimal:
    try:
        value = Decimal(str(raw))
    except (InvalidOperation, ValueError) as exc:
        raise Problem(f"{name} must be an amount like 800000.00.") from exc
    if not value.is_finite() or value < 0 or (positive and value == 0):
        raise Problem(f"{name} must be {'more than' if positive else 'at least'} zero.")
    return value


def _check_name(name: Any, scope: str, owner: uuid.UUID | None, exclude: uuid.UUID | None) -> str:
    text = str(name or "").strip()
    if not 1 <= len(text) <= 80:
        raise Problem("Give the goal a name of 1 to 80 characters.")
    clash = m.Goal.objects.filter(
        name__iexact=text, scope=scope, owner_person_id=owner, status__in=OPEN_STATES
    ).exclude(id=exclude)
    if clash.exists():
        raise Conflict("You already have a goal with that name.", code="goal_name_taken")
    return text


def _next_priority() -> int:
    top = m.Goal.objects.aggregate(top=Max("priority"))["top"]
    return (top or 0) + 1


def _snapshot(goal: m.Goal) -> dict[str, Any]:
    return {
        "name": goal.name,
        "type": goal.type,
        "scope": goal.scope,
        "shared": goal.shared,
        "target_kind": goal.target_kind,
        "target_amount": None if goal.target_amount is None else f"{goal.target_amount:f}",
        "target_date": goal.target_date.isoformat() if goal.target_date else None,
        "inflation_rate": None if goal.inflation_rate is None else f"{goal.inflation_rate:f}",
        "planned_monthly": None if goal.planned_monthly is None else f"{goal.planned_monthly:f}",
        "priority": goal.priority,
        "status": goal.status,
    }


@transaction.atomic
def create_goal(caller: Caller, data: dict[str, Any]) -> m.Goal:
    scope = data.get("scope", "household")
    if scope not in ("household", "personal"):
        raise Problem("The scope is household or personal.")
    owner = caller.person_id if scope == "personal" else None
    if not policy.can_create(Scope(scope), owner, caller.viewer):
        raise NotAllowed("Only the household owner can create a household goal.")
    kind = data.get("type")
    if kind not in {t.value for t in GoalType}:
        raise Problem("Pick a goal type: emergency fund, wedding, vacation, and so on.")
    name = _check_name(data.get("name"), scope, owner, None)
    emergency = kind == GoalType.EMERGENCY_FUND
    if (
        emergency
        and m.Goal.objects.filter(
            type="emergency_fund", status="active", scope=scope, owner_person_id=owner
        ).exists()
    ):
        raise Conflict("There is already an active emergency fund here.", code="one_emergency_fund")
    ensure = assumptions.ensure_defaults()
    day = today()
    amount = None
    target_kind = TargetKind.EMERGENCY_COMPUTED
    rate = None
    target_date = _date(data.get("target_date"))
    if not emergency:
        amount = _decimal(data.get("target_amount"), "The target amount", positive=True)
        if target_date is None:
            raise Problem("Give the goal a target date.")
        target_kind = TargetKind.FIXED
        if data.get("inflation_rate") is not None:
            rate = assumptions.parse_rate(data["inflation_rate"], "The inflation rate")
            if rate < 0:
                raise Problem("The inflation rate must be between 0 and 1.")
            target_kind = TargetKind.INFLATION_ADJUSTED
    planned = data.get("planned_monthly")
    shared = bool(data.get("shared", False))
    if shared and (scope == "personal" or not policy.can_set_shared(caller.viewer)):
        raise NotAllowed("Only the owner can share a household goal.")
    goal = m.Goal.objects.create(
        name=name,
        type=kind,
        scope=scope,
        owner_person_id=owner,
        created_by_person_id=caller.person_id,
        shared=shared,
        target_kind=target_kind.value,
        target_amount=amount,
        inflation_rate=rate,
        inflation_base_date=day if rate is not None else None,
        target_date=target_date,
        priority=int(data["priority"]) if data.get("priority") else _next_priority(),
        planned_monthly=None if planned is None else _decimal(planned, "The planned amount"),
        notes=data.get("notes"),
        created_by=caller.actor_label,
    )
    if emergency:
        months = int(data.get("months_multiple") or ensure.default_emergency_months)
        _check_months(months)
        override = data.get("override_target")
        m.GoalEmergencyFund.objects.create(
            goal=goal,
            months_multiple=months,
            override_target=None
            if override is None
            else _decimal(override, "The target", positive=True),
        )
    audit_log.audit(caller.audit, "create", "goal", goal.id, after=_snapshot(goal))
    return goal


def _check_months(months: int) -> None:
    if not 1 <= months <= 36:
        raise Problem("Months of cover must be between 1 and 36.")


def _date(raw: Any) -> dt.date | None:
    if raw in (None, ""):
        return None
    if isinstance(raw, dt.date):
        return raw
    try:
        return dt.date.fromisoformat(str(raw))
    except ValueError as exc:
        raise Problem("Dates look like 2027-12-01.") from exc


@transaction.atomic
def update_goal(
    caller: Caller, goal_id: uuid.UUID, version: int | None, data: dict[str, Any]
) -> m.Goal:
    goal = get_manageable(caller, goal_id)
    require_open(goal)
    if version is not None and goal.version != version:
        raise VersionMismatch("This goal changed since you loaded it. Reload and try again.")
    unknown = set(data) - EDITABLE - {"shared"}
    if unknown:
        raise Problem(f"These fields can't be changed here: {', '.join(sorted(unknown))}.")
    before = _snapshot(goal)
    if "name" in data:
        goal.name = _check_name(data["name"], goal.scope, goal.owner_person_id, goal.id)
    emergency = goal.type == GoalType.EMERGENCY_FUND
    if not emergency:
        if "target_amount" in data:
            goal.target_amount = _decimal(data["target_amount"], "The target amount", positive=True)
        if "target_date" in data:
            parsed = _date(data["target_date"])
            if parsed is None:
                raise Problem("A goal needs a target date.")
            goal.target_date = parsed
        if "inflation_rate" in data:
            raw = data["inflation_rate"]
            if raw is None:
                goal.inflation_rate, goal.inflation_base_date = None, None
                goal.target_kind = TargetKind.FIXED.value
            else:
                goal.inflation_rate = assumptions.parse_rate(raw, "The inflation rate")
                if goal.inflation_rate < 0:
                    raise Problem("The inflation rate must be between 0 and 1.")
                goal.target_kind = TargetKind.INFLATION_ADJUSTED.value
                goal.inflation_base_date = today()
        if goal.inflation_rate is not None and ("target_amount" in data or "target_date" in data):
            goal.inflation_base_date = today()
    elif {"target_amount", "inflation_rate"} & set(data):
        raise Problem("An emergency fund's target is computed; set months or an override instead.")
    elif "target_date" in data:
        goal.target_date = _date(data["target_date"])
    if "planned_monthly" in data:
        raw = data["planned_monthly"]
        goal.planned_monthly = None if raw is None else _decimal(raw, "The planned amount")
    if "notes" in data:
        goal.notes = data["notes"]
    if "shared" in data:
        if not policy.can_set_shared(caller.viewer) or goal.scope == "personal":
            raise NotAllowed("Only the owner can share a household goal.")
        goal.shared = bool(data["shared"])
    goal.version += 1
    goal.save()
    after = _snapshot(goal)
    action = (
        "share"
        if before["shared"] != after["shared"]
        and len({k for k in after if after[k] != before[k]}) == 1
        else "edit"
    )
    audit_log.audit(caller.audit, action, "goal", goal.id, before=before, after=after)
    return goal


@transaction.atomic
def reorder(caller: Caller, ordered_ids: Sequence[uuid.UUID]) -> list[m.Goal]:
    """Put the caller's visible goals in a new order; the ranks they occupy are redistributed."""
    visible = {g.id: g for g in visible_goals(caller, ["active"])}
    if len(set(ordered_ids)) != len(ordered_ids):
        raise Problem("List each goal once.")
    if set(ordered_ids) != set(visible):
        raise Problem("List every active goal you can see, each once.")
    for goal_id in ordered_ids:
        if not policy.can_manage(facts_of(visible[goal_id]), caller.viewer):
            raise NotAllowed("You can only reorder goals you manage.")
    new = overview_rules.reorder({g: visible[g].priority for g in ordered_ids}, ordered_ids)
    for goal_id, rank in new.items():
        goal = visible[goal_id]
        if goal.priority != rank:
            before = goal.priority
            goal.priority = rank
            goal.version += 1
            goal.save()
            audit_log.audit(
                caller.audit,
                "reprioritise",
                "goal",
                goal.id,
                before={"priority": before},
                after={"priority": rank},
            )
    return visible_goals(caller, ["active"])
