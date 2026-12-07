"""Progress, counted amounts and free balances, computed on read from the ports (R3, FR-004).

Nothing here is stored. A source whose value cannot be known is Unknown with its reason and adds
nothing to the total; it is never counted as zero.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from pfm.goals.application import ports as p
from pfm.goals.application.services import emergency_fund
from pfm.goals.domain import inflation as inflation_rules
from pfm.goals.domain import progress as progress_rules
from pfm.goals.domain import waterfall
from pfm.goals.domain.types import ZERO, GoalType, TargetKind, months_between
from pfm.goals.infrastructure import models as m

PROVIDER_DOWN = "provider_not_available"


@dataclass(frozen=True)
class SourceFigure:
    key: str
    kind: str  # account | holding | earmark
    source_id: uuid.UUID  # the GoalSource or Earmark id
    ref_id: uuid.UUID  # the account or holding id
    label: str
    last4: str | None
    counted: Decimal | None
    balance_inr: Decimal | None
    as_of: dt.date | None
    fact_status: str
    cost_inr: Decimal | None = None
    unknown_reason: str | None = None
    excluded_reason: str | None = None
    earmark_amount: Decimal | None = None
    shortfall: Decimal | None = None
    member_id: uuid.UUID | None = None
    linked_by: uuid.UUID | None = None
    linked_on: dt.date | None = None
    asset_type: str = "cash_savings"
    rates: Any = None  # SourceValue, kept for the projection


@dataclass(frozen=True)
class TargetFigure:
    effective: Decimal | None
    today_amount: Decimal | None  # inflation-adjusted: the amount in today's money
    computed: Decimal | None  # emergency fund
    override: Decimal | None
    unknown_reasons: tuple[str, ...] = ()


@dataclass(frozen=True)
class GoalFigures:
    goal: m.Goal
    target: TargetFigure
    sources: list[SourceFigure]
    progress: progress_rules.Progress
    emergency: emergency_fund.EmergencyView | None = None
    as_of: dt.date = dt.date.min
    notes: list[str] = field(default_factory=list)


def target_of(
    goal: m.Goal, as_of: dt.date, inputs: emergency_fund.EmergencyInputs | None = None
) -> tuple[TargetFigure, emergency_fund.EmergencyView | None]:
    kind = TargetKind(goal.target_kind)
    if kind is TargetKind.FIXED:
        return TargetFigure(goal.target_amount, None, None, None), None
    if kind is TargetKind.INFLATION_ADJUSTED:
        assert goal.target_amount is not None and goal.target_date is not None
        months = max(months_between(goal.inflation_base_date or as_of, goal.target_date), 0)
        future = inflation_rules.future_target(goal.target_amount, goal.inflation_rate, months)
        return TargetFigure(future, goal.target_amount, None, None), None
    view = emergency_fund.view_of(goal, as_of, inputs)
    reasons = view.inputs.unknown_reasons if view.effective_target is None else ()
    return TargetFigure(
        view.effective_target, None, view.computed_target, view.override_target, reasons
    ), view


def current_amounts(earmark_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, Decimal]:
    """The latest amount_after per earmark."""
    latest: dict[uuid.UUID, tuple[Any, Decimal]] = {}
    rows = m.EarmarkChange.objects.filter(earmark_id__in=list(earmark_ids))
    for row in rows.order_by("effective_on", "created_at", "id"):
        latest[row.earmark_id] = ((row.effective_on, row.created_at), row.amount_after)
    return {k: v[1] for k, v in latest.items()}


def _values(
    kind: str, ids: list[uuid.UUID], as_of: dt.date, basis: str
) -> dict[uuid.UUID, p.SourceValue] | p.Unavailable:
    if not ids:
        return {}
    ports = p.current()
    port = ports.accounts if kind == "account" else ports.holdings
    return port.values(ids, as_of, basis)


def _unknown_value(kind: str, ref: uuid.UUID, reason: str) -> p.SourceValue:
    return p.SourceValue(
        kind=kind, id=ref, label="Unavailable", value_inr=None, unknown_reason=reason
    )


def figures_for(
    goals: Sequence[m.Goal], as_of: dt.date, basis: str = "responsibility"
) -> dict[uuid.UUID, GoalFigures]:
    goal_ids = [g.id for g in goals]
    live = list(m.GoalSource.objects.filter(goal_id__in=goal_ids, ended_on__isnull=True))
    own_earmarks = list(m.Earmark.objects.filter(goal_id__in=goal_ids, ended_on__isnull=True))
    account_ids = {s.source_id for s in live if s.source_kind == "account"} | {
        e.account_id for e in own_earmarks
    }
    # every goal's earmarks on those accounts take part in the waterfall, visible or not
    all_earmarks = list(
        m.Earmark.objects.filter(
            account_id__in=account_ids,
            ended_on__isnull=True,
            goal__status__in=["active", "achieved"],
        ).select_related("goal")
    )
    amounts = current_amounts([e.id for e in all_earmarks])
    holding_ids = [s.source_id for s in live if s.source_kind == "holding"]
    acc_values = _values("account", sorted(account_ids, key=str), as_of, basis)
    hold_values = _values("holding", sorted(holding_ids, key=str), as_of, basis)

    def value_of(kind: str, ref: uuid.UUID) -> p.SourceValue:
        found = acc_values if kind == "account" else hold_values
        if isinstance(found, p.Unavailable):
            return _unknown_value(kind, ref, found.reason)
        return found.get(ref) or _unknown_value(kind, ref, "no_value")

    claims = [
        waterfall.Claim(
            e.id,
            e.goal_id,
            e.account_id,
            e.member_person_id,
            amounts.get(e.id, ZERO),
            e.goal.priority,
            e.goal.created_at,
        )
        for e in all_earmarks
    ]
    cover: dict[tuple[uuid.UUID, uuid.UUID], Decimal | None] = {}
    for claim in claims:
        value = value_of("account", claim.account_id)
        cover[(claim.account_id, claim.member_id)] = (
            None if value.value_inr is None else value.shares.get(claim.member_id, ZERO)
        )
    allocated = waterfall.allocate(claims, cover)
    eligible_goals = {g.id: g for g in goals}
    out: dict[uuid.UUID, GoalFigures] = {}
    shared_inputs: emergency_fund.EmergencyInputs | None = None
    for goal in goals:
        figures: list[SourceFigure] = []
        for src in (s for s in live if s.goal_id == goal.id):
            v = value_of(src.source_kind, src.source_id)
            counted: Decimal | None = None
            if v.value_inr is not None:
                counted = v.shares.get(src.linked_by, ZERO) if v.shares else v.value_inr
            figures.append(
                SourceFigure(
                    key=f"source:{src.id}",
                    kind=src.source_kind,
                    source_id=src.id,
                    ref_id=src.source_id,
                    label=v.label,
                    last4=v.last4,
                    counted=counted,
                    balance_inr=v.value_inr,
                    as_of=v.as_of,
                    fact_status=_status(v),
                    cost_inr=v.cost_inr,
                    unknown_reason=v.unknown_reason,
                    excluded_reason="no_longer_eligible" if src.ineligible_since else None,
                    linked_by=src.linked_by,
                    linked_on=src.linked_on,
                    asset_type=v.asset_type,
                    rates=v,
                )
            )
        for e in (e for e in own_earmarks if e.goal_id == goal.id):
            v = value_of("account", e.account_id)
            got = allocated.get(e.id, waterfall.Counted(None, None))
            figures.append(
                SourceFigure(
                    key=f"earmark:{e.id}",
                    kind="earmark",
                    source_id=e.id,
                    ref_id=e.account_id,
                    label=v.label,
                    last4=v.last4,
                    counted=got.counted,
                    balance_inr=v.value_inr,
                    as_of=v.as_of,
                    fact_status=_status(v),
                    unknown_reason=v.unknown_reason,
                    earmark_amount=amounts.get(e.id, ZERO),
                    shortfall=got.shortfall,
                    member_id=e.member_person_id,
                    asset_type=v.asset_type,
                    rates=v,
                )
            )
        if goal.type == GoalType.EMERGENCY_FUND and shared_inputs is None:
            shared_inputs = emergency_fund.read_inputs(as_of, emergency_fund.goal_window())
        target, emergency = target_of(goal, as_of, shared_inputs)
        prog = progress_rules.compute(
            [
                progress_rules.CountedSource(
                    f.key, f.kind, f.label, f.counted, f.unknown_reason, f.excluded_reason
                )
                for f in figures
            ],
            target.effective,
        )
        out[goal.id] = GoalFigures(goal, target, figures, prog, emergency, as_of)
    del eligible_goals
    return out


def _status(v: p.SourceValue) -> str:
    return "Unknown" if v.value_inr is None else v.fact_status


def account_summary(
    account_id: uuid.UUID, person: uuid.UUID, as_of: dt.date, basis: str
) -> dict[str, Any]:
    """The caller's share of one account, what they have earmarked on it, the free balance and the
    over-earmark amount (FR-003). Other members' earmarks are never shown."""
    earmarks = list(
        m.Earmark.objects.filter(
            account_id=account_id,
            member_person_id=person,
            ended_on__isnull=True,
            goal__status__in=["active", "achieved"],
        ).select_related("goal")
    )
    amounts = current_amounts([e.id for e in earmarks])
    value = _values("account", [account_id], as_of, basis)
    single = None if isinstance(value, p.Unavailable) else value.get(account_id)
    if single is None or single.value_inr is None:
        return {"cover": None, "free": None, "over_earmarked": None, "earmark_rows": []}
    claims = [
        waterfall.Claim(
            e.id,
            e.goal_id,
            e.account_id,
            e.member_person_id,
            amounts.get(e.id, ZERO),
            e.goal.priority,
            e.goal.created_at,
        )
        for e in earmarks
    ]
    cover = single.shares.get(person, ZERO)
    position = waterfall.account_position({person: cover}, claims)
    counted = waterfall.allocate(claims, {(account_id, person): cover})
    return {
        "cover": cover,
        "free": position.free,
        "over_earmarked": position.over_earmarked,
        "earmark_rows": [
            {
                "goal_id": str(e.goal_id),
                "goal_name": e.goal.name,
                "amount": {"amount": f"{amounts.get(e.id, ZERO):.2f}", "currency": "INR"},
                "counted": {"amount": f"{(counted[e.id].counted or ZERO):.2f}", "currency": "INR"},
            }
            for e in earmarks
        ],
    }
