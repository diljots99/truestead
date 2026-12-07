"""Alert planning (research R4): a pure function of dates and match state."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass


@dataclass(frozen=True)
class DueState:
    policy_id: str
    due_id: str
    due_date: dt.date
    grace_end_date: dt.date | None
    paid: bool
    skipped: bool = False


@dataclass(frozen=True)
class PlannedAlert:
    type: str
    dedupe_key: str
    policy_id: str
    due_date: dt.date


def key(policy_id: str, due_id: str, alert_type: str) -> str:
    return f"{policy_id}:{due_id}:{alert_type}"


def plan_due_alerts(due: DueState, today: dt.date, urgent_days: int = 7) -> list[PlannedAlert]:
    """The alerts that should exist today for one due. A paid or skipped due has none."""
    if due.paid or due.skipped:
        return []
    out: list[PlannedAlert] = []

    def add(kind: str) -> None:
        out.append(
            PlannedAlert(kind, key(due.policy_id, due.due_id, kind), due.policy_id, due.due_date)
        )

    if today >= due.due_date:
        add("premium_unmatched")
    if due.grace_end_date is not None:
        urgent_on = due.grace_end_date - dt.timedelta(days=urgent_days)
        if urgent_on <= due.due_date:
            # Grace shorter than the warning window: the urgent alert replaces the grace one.
            urgent_on = due.due_date
        if today >= urgent_on and today <= due.grace_end_date:
            add("lapse_risk_urgent")
        if today > due.grace_end_date:
            add("may_have_lapsed")
    return out


def plan_renewal_alerts(
    *,
    policy_id: str,
    renewal_date: dt.date | None,
    today: dt.date,
    offsets: tuple[int, ...] = (30, 7),
    renewed: bool = False,
    closed: bool = False,
) -> list[PlannedAlert]:
    if renewal_date is None or renewed or closed:
        return []
    out = []
    for offset in offsets:
        if renewal_date - dt.timedelta(days=offset) <= today <= renewal_date:
            name = f"renewal_{offset}"
            out.append(
                PlannedAlert(
                    name, f"{policy_id}:{renewal_date.isoformat()}:{name}", policy_id, renewal_date
                )
            )
    return out
