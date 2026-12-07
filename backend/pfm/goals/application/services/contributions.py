"""Monthly contributions and growth per goal, computed on read (R6, OQ-4, OQ-16, FR-015).

Account and holding sources contribute what moved in or out, less growth. The month a source is
linked is the starting point, not a contribution, so it is left out of the history. Earmark
changes count in the month they take effect.
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass, field
from decimal import Decimal

from pfm.goals.application import ports as p
from pfm.goals.application.context import Caller
from pfm.goals.application.services import assumptions
from pfm.goals.application.services import goals as goal_service
from pfm.goals.domain import contributions as rules
from pfm.goals.domain import policy
from pfm.goals.domain.types import ZERO, last_completed_months, month_key
from pfm.goals.infrastructure import models as m


@dataclass
class MonthRow:
    month: str
    contribution: Decimal = ZERO
    growth: Decimal = ZERO
    by_member: dict[uuid.UUID, Decimal] = field(default_factory=dict)
    unknown: bool = False


@dataclass(frozen=True)
class History:
    months: list[MonthRow]
    average: Decimal | None
    months_used: int


def _live_in(month: str, linked_on: dt.date, ended_on: dt.date | None) -> bool:
    start, end = month_key(linked_on), month_key(ended_on) if ended_on else "9999-12"
    return start < month <= end  # the link month itself is the starting point


def build(goal: m.Goal, months: list[str]) -> list[MonthRow]:
    """One row per month in which the goal had a live source (the link month excluded)."""
    sources = list(m.GoalSource.objects.filter(goal=goal))
    earmarks = list(m.Earmark.objects.filter(goal=goal))
    changes = list(m.EarmarkChange.objects.filter(earmark__goal=goal))
    flows = p.current().flows
    acc_ids = [s.source_id for s in sources if s.source_kind == "account"]
    hold_ids = [s.source_id for s in sources if s.source_kind == "holding"]
    acc_flows = flows.account_flows(acc_ids, months) if acc_ids else {}
    hold_flows = flows.holding_flows(hold_ids, months) if hold_ids else {}
    rows: list[MonthRow] = []
    for month in months:
        live_sources = [s for s in sources if _live_in(month, s.linked_on, s.ended_on)]
        month_changes = [c for c in changes if month_key(c.effective_on) == month]
        live_earmarks = [
            e
            for e in earmarks
            if month_key(e.created_on)
            <= month
            <= (month_key(e.ended_on) if e.ended_on else "9999-12")
        ]
        if not live_sources and not live_earmarks:
            continue
        row = MonthRow(month)
        for s in live_sources:
            found = acc_flows if s.source_kind == "account" else hold_flows
            if isinstance(found, p.Unavailable) or s.source_id not in found:
                row.unknown = True
                continue
            flow = found[s.source_id].get(month)
            if flow is None:
                row.unknown = True
                continue
            row.contribution += flow.contribution
            row.growth += flow.growth
            row.by_member[s.linked_by] = row.by_member.get(s.linked_by, ZERO) + flow.contribution
        by_earmark = {e.id: e for e in earmarks}
        for change in month_changes:
            member = by_earmark[change.earmark_id].member_person_id
            row.contribution += change.delta
            row.by_member[member] = row.by_member.get(member, ZERO) + change.delta
        rows.append(row)
    return rows


def history(goal: m.Goal, today: dt.date) -> History:
    cfg = assumptions.settings()
    months = last_completed_months(today, cfg.average_window_months)
    rows = build(goal, months)
    known = [r.contribution for r in rows if not r.unknown]
    return History(rows, rules.average(known, cfg.min_history_months), len(known))


def for_caller(
    caller: Caller, goal_id: uuid.UUID, today: dt.date, months: int | None = None
) -> tuple[m.Goal, list[MonthRow], History, bool]:
    """History for a caller. A contributing member of an unshared goal gets only their own rows
    (R15); the last element says whether the rows were cut that way."""
    goal = goal_service.get_goal(caller, goal_id, allow_own_only=True)
    own_only = goal_service.access_of(caller, goal) is policy.Access.OWN_ONLY
    window = months or int(assumptions.settings().average_window_months)
    rows = build(goal, last_completed_months(today, window))
    if own_only or (not caller.is_owner and goal.scope == "household"):
        for row in rows:
            row.by_member = {k: v for k, v in row.by_member.items() if k == caller.person_id}
    cfg = assumptions.settings()
    known = [r.contribution for r in rows if not r.unknown]
    full = History(rows, rules.average(known, cfg.min_history_months), len(known))
    return goal, rows, full, own_only
