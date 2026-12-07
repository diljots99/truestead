"""Projections: completion date, required monthly amount, status (US3, R5). Always estimates.

Two runs are always made: with each source's stated growth rate and with no growth. Every result
carries the assumptions it used. A projection is never mixed into a fact.
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.db import transaction

from pfm.goals.application import audit as audit_log
from pfm.goals.application.context import Caller
from pfm.goals.application.errors import NotAllowed, Problem
from pfm.goals.application.services import assumptions as assumption_service
from pfm.goals.application.services import contributions, figures
from pfm.goals.application.services import goals as goal_service
from pfm.goals.domain import assumptions as assumption_rules
from pfm.goals.domain import policy
from pfm.goals.domain import projection as sim
from pfm.goals.domain import rates as rate_rules
from pfm.goals.domain import required as required_rules
from pfm.goals.domain import status as status_rules
from pfm.goals.domain.types import ASSET_TYPES, ZERO, Assumption, months_between
from pfm.goals.infrastructure import models as m


@dataclass(frozen=True)
class RunView:
    projectable: bool
    reason: str | None
    months: int | None
    completion: dt.date | None
    contribution: Decimal | None


@dataclass(frozen=True)
class ProjectionView:
    basis: str  # actual_average | planned
    with_assumptions: RunView
    no_growth: RunView
    assumptions: list[Assumption]
    run: sim.Run | None


@dataclass(frozen=True)
class RequiredView:
    months_to_target: int | None
    with_assumptions: Decimal | None
    no_growth: Decimal | None
    remaining: Decimal
    assumptions: list[Assumption]


@dataclass(frozen=True)
class ProjectionSet:
    goal: m.Goal
    as_of: dt.date
    status: status_rules.Standing
    projections: list[ProjectionView]
    required: RequiredView | None
    figures: figures.GoalFigures


def overrides_of(goal_id: uuid.UUID) -> dict[str, Decimal]:
    return {o.asset_type: o.annual_rate for o in m.GoalRateOverride.objects.filter(goal_id=goal_id)}


def sim_sources(
    fig: figures.GoalFigures, as_of: dt.date
) -> tuple[list[sim.SimSource], list[assumption_rules.SourceRateInfo], int]:
    defaults = assumption_service.household_rates(as_of)
    overrides = overrides_of(fig.goal.id)
    out: list[sim.SimSource] = []
    infos: list[assumption_rules.SourceRateInfo] = []
    unknown = 0
    for source in fig.sources:
        if source.counted is None or source.excluded_reason:
            unknown += 1
            continue
        v = source.rates
        resolved = rate_rules.resolve(
            rate_rules.SourceRates(
                v.asset_type, v.contractual_rate, v.maturity_date, v.account_rate, v.declared_rate
            ),
            defaults,
            overrides,
            as_of,
        )
        matures_in = (
            max(months_between(as_of, resolved.matures_on), 0) if resolved.matures_on else None
        )
        out.append(
            sim.SimSource(
                source.counted, resolved.rate, matures_in, resolved.after_maturity_rate or ZERO
            )
        )
        infos.append(
            assumption_rules.SourceRateInfo(f"{source.label}", resolved.rate, resolved.origin)
        )
    return out, infos, unknown


def _run_view(run: sim.Run, contribution: Decimal) -> RunView:
    if run.outcome in (sim.Outcome.REACHED, sim.Outcome.ALREADY):
        return RunView(True, None, run.months, run.completion, contribution)
    reason = (
        "beyond_50_years"
        if run.outcome is sim.Outcome.BEYOND_HORIZON
        else "not_reached_at_this_rate"
    )
    return RunView(False, reason, None, None, contribution)


def project(
    caller: Caller, goal_id: uuid.UUID, as_of: dt.date, basis: str = "responsibility"
) -> ProjectionSet:
    goal = goal_service.get_goal(caller, goal_id)
    fig = figures.figures_for([goal], as_of, basis)[goal.id]
    return build(goal, fig, as_of)


def build(goal: m.Goal, fig: figures.GoalFigures, as_of: dt.date) -> ProjectionSet:
    cfg = assumption_service.settings()
    target = fig.target.effective
    hist = contributions.history(goal, as_of)
    sources, infos, _unknown = sim_sources(fig, as_of)
    months_left = months_between(as_of, goal.target_date) if goal.target_date else None
    passed = bool(goal.target_date and goal.target_date < as_of)
    target_basis = {
        "fixed": "fixed amount",
        "inflation_adjusted": "future amount after inflation",
        "emergency_computed": "computed emergency-fund target",
    }[goal.target_kind]
    projections: list[ProjectionView] = []
    primary: sim.Run | None = None
    if target is not None:
        candidates: list[tuple[str, Decimal | None, str]] = [
            ("actual_average", hist.average, "average of recent months"),
            ("planned", goal.planned_monthly, "planned by the owner"),
        ]
        for basis_name, amount, source_text in candidates:
            if amount is None:
                continue
            with_g = sim.simulate(sources, amount, target, as_of, horizon=cfg.horizon_months)
            no_g = sim.simulate(
                sources, amount, target, as_of, growth=False, horizon=cfg.horizon_months
            )
            if primary is None:
                primary = with_g
            projections.append(
                ProjectionView(
                    basis_name,
                    _run_view(with_g, amount),
                    _run_view(no_g, amount),
                    assumption_rules.build(
                        contribution_basis=source_text,
                        contribution=amount,
                        sources=infos,
                        horizon_months=cfg.horizon_months,
                        target_basis=target_basis,
                        inflation_rate=goal.inflation_rate,
                    ),
                    with_g,
                )
            )
    required = _required(
        goal, fig, sources, infos, as_of, months_left, passed, target, target_basis, cfg
    )
    standing = status_rules.standing(
        primary,
        months_left,
        target_date_passed=passed and goal.status == "active",
        margin=cfg.completion_status_margin_months,
    )
    if target is None and months_left is not None:
        standing = status_rules.Standing.UNKNOWN
    return ProjectionSet(goal, as_of, standing, projections, required, fig)


def _required(
    goal: m.Goal,
    fig: figures.GoalFigures,
    sources: list[sim.SimSource],
    infos: list[assumption_rules.SourceRateInfo],
    as_of: dt.date,
    months_left: int | None,
    passed: bool,
    target: Decimal | None,
    target_basis: str,
    cfg: Any,
) -> RequiredView | None:
    if target is None:
        return None
    remaining = max(target - fig.progress.total, ZERO)
    if months_left is None or passed:
        return RequiredView(
            months_left, None, None, remaining, _assumptions(infos, cfg, target_basis, goal, None)
        )
    months = max(months_left, 1)
    cash = assumption_service.household_rates(as_of)["cash_savings"]
    with_g = required_rules.required_contribution(sources, target, months, sim.monthly_rate(cash))
    no_g = required_rules.required_contribution(sources, target, months, ZERO, growth=False)
    return RequiredView(
        months_left, with_g, no_g, remaining, _assumptions(infos, cfg, target_basis, goal, with_g)
    )


def _assumptions(
    infos: list[assumption_rules.SourceRateInfo],
    cfg: Any,
    target_basis: str,
    goal: m.Goal,
    amount: Decimal | None,
) -> list[Assumption]:
    return assumption_rules.build(
        contribution_basis="required to reach the target by its date",
        contribution=amount,
        sources=infos,
        horizon_months=cfg.horizon_months,
        target_basis=target_basis,
        inflation_rate=goal.inflation_rate,
    )


@transaction.atomic
def replace_overrides(
    caller: Caller, goal_id: uuid.UUID, rows: list[dict[str, Any]]
) -> list[m.GoalRateOverride]:
    goal = goal_service.get_goal(caller, goal_id)
    if not policy.can_manage(goal_service.facts_of(goal), caller.viewer):
        raise NotAllowed("Only the owner of the goal can change its growth rates.")
    goal_service.require_open(goal)
    seen: set[str] = set()
    parsed: dict[str, Decimal] = {}
    for row in rows:
        asset = row.get("asset_type")
        if asset not in ASSET_TYPES:
            raise Problem(f"{asset} is not an asset type.")
        if asset in seen:
            raise Problem("List each asset type once.")
        seen.add(asset)
        parsed[asset] = assumption_service.parse_rate(row.get("annual_rate"), asset)
    before = {k: f"{v:f}" for k, v in overrides_of(goal.id).items()}
    m.GoalRateOverride.objects.filter(goal=goal).delete()
    for asset, rate in parsed.items():
        m.GoalRateOverride.objects.create(goal=goal, asset_type=asset, annual_rate=rate)
    audit_log.audit(
        caller.audit,
        "rate_override",
        "goal",
        goal.id,
        before=before,
        after={k: f"{v:f}" for k, v in parsed.items()},
    )
    return list(m.GoalRateOverride.objects.filter(goal=goal).order_by("asset_type"))
