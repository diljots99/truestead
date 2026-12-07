"""JSON shapes for the goals API (contracts/openapi.yaml). Money is {amount, currency}; rates and
amounts are decimal strings; facts and estimates carry their own labels."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from pfm.goals.application.services import contributions, emergency_fund, figures, projections
from pfm.goals.application.services import overview as overview_service
from pfm.goals.domain import policy
from pfm.goals.domain.types import ZERO, round_paisa
from pfm.goals.infrastructure import models as m


def money(amount: Decimal | None) -> dict[str, str] | None:
    if amount is None:
        return None
    return {"amount": f"{round_paisa(amount):f}", "currency": "INR"}


def money_req(amount: Decimal) -> dict[str, str]:
    return {"amount": f"{round_paisa(amount):f}", "currency": "INR"}


def day(value: dt.date | None) -> str | None:
    return value.isoformat() if value else None


def rate(value: Decimal | None) -> str | None:
    return None if value is None else f"{value:f}"


def fact_status(fig: figures.GoalFigures) -> str:
    """The progress fact is Unknown when nothing known is counted and something is unknown."""
    if fig.progress.excludes_unknown and fig.progress.total == ZERO:
        return "Unknown"
    statuses = {s.fact_status for s in fig.sources if s.counted is not None}
    if not statuses:
        return "Derived"
    for level in ("Inferred", "Derived", "Verified"):
        if level in statuses:
            return level
    return "Derived"  # pragma: no cover


def progress_summary(fig: figures.GoalFigures) -> dict[str, Any]:
    over = any((s.shortfall or ZERO) > ZERO for s in fig.sources)
    return {
        "counted": money_req(fig.progress.total),
        "percent": None if fig.progress.percent is None else f"{fig.progress.percent:f}",
        "fact_status": fact_status(fig),
        "source_count": len(fig.sources),
        "has_unknown_sources": fig.progress.excludes_unknown,
        "over_earmarked": over,
        "no_money_linked": fig.progress.no_money_linked,
    }


def goal_json(
    goal: m.Goal,
    fig: figures.GoalFigures | None,
    access: policy.Access,
    as_of: dt.date,
) -> dict[str, Any]:
    full = access is policy.Access.FULL and fig is not None
    data: dict[str, Any] = {
        "id": str(goal.id),
        "name": goal.name,
        "type": goal.type,
        "scope": goal.scope,
        "owner_person_id": str(goal.owner_person_id) if goal.owner_person_id else None,
        "shared": goal.shared,
        "status": goal.status,
        "target_kind": goal.target_kind,
        "priority": goal.priority,
        "achieved_on": day(goal.achieved_on),
        "closed_on": day(goal.closed_on),
        "version": goal.version,
        "visible_progress": full,
    }
    if not full:
        data["name"] = goal.name
        return data
    assert fig is not None
    data.update(
        {
            "target_amount": money(goal.target_amount),
            "effective_target": money(fig.target.effective),
            "inflation_rate": rate(goal.inflation_rate),
            "target_date": day(goal.target_date),
            "planned_monthly": money(goal.planned_monthly),
            "notes": goal.notes,
            "progress_summary": progress_summary(fig),
            "status_estimate": {
                "label": "estimate",
                "status": projections.build(goal, fig, as_of).status.value,
            },
        }
    )
    return data


def source_json(fig: figures.SourceFigure, can_see_member: bool = True) -> dict[str, Any]:
    return {
        "source_type": fig.kind,
        "source_id": str(fig.ref_id),
        "earmark_id": str(fig.source_id) if fig.kind == "earmark" else None,
        "name": fig.label,
        "last4": fig.last4,
        "balance": money(fig.balance_inr),
        "cost": money(fig.cost_inr),
        "counted": money(fig.counted),
        "shortfall": money(fig.shortfall),
        "as_of": day(fig.as_of),
        "value_status": fig.fact_status,
        "unknown_reason": fig.unknown_reason,
        "ineligible": fig.excluded_reason == "no_longer_eligible",
        "held_in_other_name": False,
    }


def target_json(goal: m.Goal, fig: figures.GoalFigures) -> dict[str, Any]:
    note = None
    if goal.target_kind == "inflation_adjusted":
        note = f"In today's money; inflation {goal.inflation_rate:f} a year"
    elif goal.target_kind == "fixed":
        note = "No inflation assumed"
    data: dict[str, Any] = {
        "kind": goal.target_kind,
        "entered": money(goal.target_amount),
        "effective": money(fig.target.effective),
        "inflation_rate": rate(goal.inflation_rate),
        "computed": money(fig.target.computed),
    }
    if note:
        data["inflation_note"] = note
    return data


def progress_json(
    goal: m.Goal, fig: figures.GoalFigures, basis: str, below_since_achieved: bool
) -> dict[str, Any]:
    return {
        "goal_id": str(goal.id),
        "label": "fact",
        "as_of": fig.as_of.isoformat(),
        "basis": basis,
        "counted": money_req(fig.progress.total),
        "target": target_json(goal, fig),
        "percent": None if fig.progress.percent is None else f"{fig.progress.percent:f}",
        "fact_status": fact_status(fig),
        "sources": [source_json(s) for s in fig.sources],
        "achieved_on": day(goal.achieved_on),
        "below_target_since_achievement": below_since_achieved,
        "excludes_unknown_sources": fig.progress.excludes_unknown,
        "no_money_linked": fig.progress.no_money_linked,
        "note": (
            "No money linked yet"
            if fig.progress.no_money_linked
            else (
                "Excludes sources whose value is Unknown" if fig.progress.excludes_unknown else ""
            )
        ),
    }


def goal_source_json(source: m.GoalSource, name: str | None = None) -> dict[str, Any]:
    return {
        "id": str(source.id),
        "goal_id": str(source.goal_id),
        "source_kind": source.source_kind,
        "source_id": str(source.source_id),
        "name": name or "",
        "linked_on": source.linked_on.isoformat(),
        "ended_on": day(source.ended_on),
        "end_reason": source.end_reason,
        "ineligible_since": day(source.ineligible_since),
    }


def earmark_json(
    earmark: m.Earmark,
    history: list[m.EarmarkChange],
    counted: Decimal | None,
    shortfall: Decimal | None,
) -> dict[str, Any]:
    latest = history[-1].amount_after if history else ZERO
    return {
        "id": str(earmark.id),
        "goal_id": str(earmark.goal_id),
        "account_id": str(earmark.account_id),
        "member_person_id": str(earmark.member_person_id),
        "amount": money_req(latest),
        "counted": money(counted),
        "shortfall": money(shortfall),
        "ended_on": day(earmark.ended_on),
        "history": [
            {
                "effective_on": h.effective_on.isoformat(),
                "amount_after": money_req(h.amount_after),
                "delta": money_req(h.delta),
                "reason": h.reason,
                "note": h.note,
            }
            for h in history
        ],
    }


def _assumption(a: Any) -> dict[str, Any]:
    kind_map = {"contribution": "contribution", "growth_rate": "growth_rate"}
    return {
        "kind": a.kind
        if a.kind
        in ("contribution", "growth_rate", "target", "horizon", "future_contributions", "inflation")
        else kind_map.get(a.kind, "target"),
        "subject": a.subject,
        "value": a.value,
        "origin": _origin(a.source),
        "text": f"{a.subject}: {a.value} ({a.source.replace('_', ' ')})",
    }


def _origin(source: str) -> str:
    known = {
        "household_default",
        "goal_override",
        "contractual",
        "account_rate",
        "rate_unknown",
    }
    if source in known:
        return source
    return {
        "declared": "declared_rate",
        "planned by the owner": "planned",
        "average of recent months": "actual_average",
    }.get(source, "not_applicable")


def _run(run: projections.RunView) -> dict[str, Any]:
    return {
        "projectable": run.projectable,
        "reason": run.reason,
        "completion_month": run.completion.strftime("%Y-%m") if run.completion else None,
        "months_from_now": run.months,
        "monthly_contribution": money(run.contribution),
    }


def projection_set_json(result: projections.ProjectionSet) -> dict[str, Any]:
    required = result.required
    return {
        "goal_id": str(result.goal.id),
        "as_of": result.as_of.isoformat(),
        "label": "estimate",
        "status": {"label": "estimate", "status": result.status.value},
        "projections": [
            {
                "label": "estimate",
                "basis": p.basis,
                "with_assumptions": _run(p.with_assumptions),
                "no_growth": _run(p.no_growth),
                "assumptions": [_assumption(a) for a in p.assumptions],
            }
            for p in result.projections
        ],
        "required": {
            "label": "estimate",
            "months_to_target": required.months_to_target if required else None,
            "with_assumptions": money(required.with_assumptions) if required else None,
            "no_growth": money(required.no_growth) if required else None,
            "remaining": money_req(required.remaining if required else ZERO),
            "assumptions": [_assumption(a) for a in required.assumptions]
            if required
            else [
                {
                    "kind": "target",
                    "subject": "target amount",
                    "value": None,
                    "origin": "not_applicable",
                    "text": "The target is Unknown, so nothing is estimated.",
                }
            ],
        },
        "not_projectable_reason": ("needs_two_months_history" if not result.projections else None),
    }


def contributions_json(
    goal: m.Goal, rows: list[contributions.MonthRow], hist: contributions.History, own_only: bool
) -> dict[str, Any]:
    return {
        "goal_id": str(goal.id),
        "months": [
            {
                "month": r.month,
                "net_contribution": money_req(r.contribution),
                "growth": money_req(r.growth),
                "unknown": r.unknown,
                "by_member": [
                    {"person_id": str(k), "net_contribution": money_req(v)}
                    for k, v in sorted(r.by_member.items(), key=lambda kv: str(kv[0]))
                ],
            }
            for r in rows
        ]
        if not own_only
        else [
            {
                "month": r.month,
                "by_member": [
                    {"person_id": str(k), "net_contribution": money_req(v)}
                    for k, v in r.by_member.items()
                ],
            }
            for r in rows
        ],
        "average": {
            "months_used": hist.months_used,
            "amount": money(hist.average),
            "label": "fact",
        },
    }


def emergency_json(goal: m.Goal, view: emergency_fund.EmergencyView) -> dict[str, Any]:
    inputs = view.inputs
    basis = inputs.essential_basis or "all_expense_categories"
    words = (
        f"Target = {view.months_multiple} months x (average monthly "
        f"{'essential' if basis == 'essential_categories' else 'expense'} spending "
        "+ monthly EMIs). "
    )
    if view.computed_target is None:
        words += "An input is Unknown, so the target can't be computed yet."
    else:
        words += (
            f"{view.months_multiple} x ({inputs.essential_average:,.2f} + {inputs.emi_total:,.2f})"
            f" = {view.computed_target:,.2f}."
        )
    if basis == "all_expense_categories":
        words += " No categories are marked essential, so all expense categories are used."
    return {
        "goal_id": str(goal.id),
        "label": "derived",
        "months_multiple": view.months_multiple,
        "essential_average": money(inputs.essential_average),
        "essential_basis": basis,
        "emi_total": money(inputs.emi_total),
        "computed_target": money(view.computed_target),
        "override_target": money(view.override_target),
        "effective_target": money(view.effective_target),
        "explanation": words,
        "eligible_tiers": ["available_now", "accessible_with_notice"],
        "unknown_inputs": list(inputs.unknown_reasons),
    }


def snapshot_json(
    snap: m.EmergencyFundSnapshot, previous: m.EmergencyFundSnapshot | None
) -> dict[str, Any]:
    cause = {k: {"amount": v, "currency": "INR"} for k, v in snap.cause.items()}
    return {
        "month": snap.month.strftime("%Y-%m"),
        "months_multiple": snap.months_multiple,
        "essential_average": money_req(snap.essential_average),
        "essential_basis": snap.essential_basis,
        "emi_total": money_req(snap.emi_total),
        "computed_target": money_req(snap.computed_target),
        "change": money(snap.computed_target - previous.computed_target) if previous else None,
        "cause": cause,
    }


def outcome_json(outcome: m.GoalOutcome) -> dict[str, Any]:
    return {
        "goal_id": str(outcome.goal_id),
        "kind": outcome.kind,
        "target": money(outcome.target_amount),
        "saved": money_req(outcome.saved_amount),
        "spent": money(outcome.spent_amount),
        "achieved_on": day(outcome.achieved_on),
        "closed_on": outcome.closed_on.isoformat(),
        "sources": outcome.sources,
        "difference_note": _difference(outcome),
    }


def _difference(outcome: m.GoalOutcome) -> str | None:
    if outcome.spent_amount is None or outcome.spent_amount == outcome.saved_amount:
        return None
    word = "more" if outcome.spent_amount > outcome.saved_amount else "less"
    return f"Spent was {word} than saved; target, saved and spent are shown side by side."


def prompt_json(prompt: m.GoalSourcePrompt) -> dict[str, Any]:
    return {
        "id": str(prompt.id),
        "goal_id": str(prompt.goal_id),
        "kind": prompt.kind,
        "ended_source_id": str(prompt.ended_source_id),
        "created_on": prompt.created_on.isoformat(),
        "resolved_on": day(prompt.resolved_on),
        "resolution": prompt.resolution,
    }


def overview_json(result: overview_service.OverviewResult) -> dict[str, Any]:
    totals = result.totals
    lines = [
        {
            "goal": goal_json(line.goal, line.fig, policy.Access.FULL, result.as_of),
            "required_monthly": money(line.required_monthly),
        }
        for line in result.lines
    ]
    difference: dict[str, Any] | None = None
    if totals.gap_vs_savings is not None:
        gap = totals.gap_vs_savings
        difference = {
            "kind": "shortfall" if gap > ZERO else ("surplus" if gap < ZERO else "none"),
            "amount": money_req(abs(gap)),
        }
    excluded = [
        {"goal_id": str(g), "reason": reason, "remaining": money(result.remaining.get(str(g)))}
        for g, reason in totals.excluded
    ]
    return {
        "as_of": result.as_of.isoformat(),
        "label": "estimate",
        "goals": lines,
        "required_monthly_total": money_req(totals.required_total),
        "savings": {
            "average_monthly_savings": money(totals.average_savings),
            "monthly_disposable_income": money(totals.disposable_income),
            "fact_status": "Derived" if totals.average_savings is not None else "Unknown",
        },
        "difference": difference,
        "excluded": excluded,
    }


def account_summary_json(
    account_id: Any, summary: dict[str, Any], as_of: dt.date
) -> dict[str, Any]:
    cover, free, over = summary["cover"], summary["free"], summary["over_earmarked"]
    taken = None if cover is None or free is None else cover - free + over
    return {
        "account_id": str(account_id),
        "balance_share": money(cover),
        "earmarked_total": money(taken),
        "free_balance": money(free),
        "over_earmarked": bool(over and over > ZERO),
        "over_earmark_amount": money(over),
        "as_of": as_of.isoformat(),
        "earmarks": summary["earmark_rows"],
    }
