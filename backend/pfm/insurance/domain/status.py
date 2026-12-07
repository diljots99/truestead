"""Derived policy status (data-model.md "State transitions"), evaluated top to bottom."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from pfm.insurance.domain.types import CLOSING_EVENTS


@dataclass(frozen=True)
class EventFact:
    kind: str
    occurred_on: dt.date


@dataclass(frozen=True)
class DueFact:
    due_date: dt.date
    grace_end_date: dt.date | None
    paid: bool
    skipped: bool = False


def derive_status(
    *,
    today: dt.date,
    term_end: dt.date | None,
    events: list[EventFact],
    dues: list[DueFact],
    renewed: bool = False,
) -> str:
    ordered = sorted(events, key=lambda e: e.occurred_on)
    for event in reversed(ordered):
        if event.kind in CLOSING_EVENTS:
            return {
                "matured": "matured",
                "surrendered": "surrendered",
                "cancelled": "cancelled",
                "free_look_cancelled": "cancelled",
            }[event.kind]
    lapse_state: str | None = None
    for event in ordered:
        if event.kind == "lapse_confirmed":
            lapse_state = "lapsed"
        elif event.kind == "revived":
            lapse_state = None
    if lapse_state:
        return lapse_state
    unpaid = [d for d in dues if not d.paid and not d.skipped and d.due_date < today]
    if unpaid:
        latest = max(unpaid, key=lambda d: d.due_date)
        if latest.grace_end_date is not None:
            return "may_have_lapsed" if today > latest.grace_end_date else "in_grace"
        return "in_grace"  # grace period not recorded: stay cautious, never assume lapse
    if term_end is not None and term_end < today and not renewed:
        return "expired"
    return "active"


STATUS_LABELS = {
    "active": "Active",
    "in_grace": "In grace period",
    "may_have_lapsed": "May have lapsed. Confirm with the insurer.",
    "lapsed": "Lapsed",
    "expired": "Term ended, not renewed",
    "matured": "Matured",
    "surrendered": "Surrendered",
    "cancelled": "Cancelled",
}
