"""All active goals against what the household can afford: facts, never advice (US6, R10)."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal

from pfm.goals.application import ports as p
from pfm.goals.application.context import Caller
from pfm.goals.application.services import figures, projections
from pfm.goals.application.services import goals as goal_service
from pfm.goals.domain import overview as rules
from pfm.goals.domain.status import Standing
from pfm.goals.infrastructure import models as m


@dataclass(frozen=True)
class GoalLine:
    goal: m.Goal
    fig: figures.GoalFigures
    required_monthly: Decimal | None
    standing: Standing


@dataclass(frozen=True)
class OverviewResult:
    as_of: dt.date
    lines: list[GoalLine]
    totals: rules.Overview
    savings_known: bool
    remaining: dict[str, Decimal | None]


def build(caller: Caller, as_of: dt.date, basis: str = "responsibility") -> OverviewResult:
    goals = goal_service.visible_goals(caller, ["active"])
    figs = figures.figures_for(goals, as_of, basis)
    lines: list[GoalLine] = []
    rows: list[rules.Row] = []
    for goal in goals:
        fig = figs[goal.id]
        result = projections.build(goal, fig, as_of)
        required = result.required.with_assumptions if result.required else None
        reason: str | None = None
        if goal.target_date is None:
            reason = "no_target_date"
        elif result.status.value == "overdue":
            reason = "overdue"
        elif required is None:
            reason = "not_projectable"
        remaining = result.required.remaining if result.required else None
        rows.append(rules.Row(goal.id, goal.priority, required, reason, remaining))
        lines.append(GoalLine(goal, fig, required, result.status))
    savings = p.current().savings.monthly_averages(as_of)
    average = None if isinstance(savings, p.Unavailable) else savings.average_savings
    income = None if isinstance(savings, p.Unavailable) else savings.disposable_income
    totals = rules.build(rows, average, income)
    return OverviewResult(
        as_of, lines, totals, average is not None, {str(r.goal_id): r.remaining for r in rows}
    )
