"""Computed display status (research R4). Paid is never stored: it is derived here.

Order of rules (data-model.md Occurrence): stored waived/cancelled/skipped win; then advance
coverage; then active matches against the amount; then overdue by date; else received or expected.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal

TERMINAL = ("waived", "cancelled", "skipped")


@dataclass(frozen=True)
class Status:
    status: str
    days_overdue: int | None = None
    remainder: Decimal | None = None


def display_status(
    state: str,
    amount: Decimal | None,
    matched_total: Decimal,
    covered: bool,
    due_date: dt.date,
    today: dt.date,
) -> Status:
    if state in TERMINAL:
        return Status(state)
    if covered:
        return Status("paid_in_advance")
    if matched_total > 0:
        if amount is None or matched_total >= amount:
            return Status("paid")
        return Status("partly_paid", remainder=amount - matched_total)
    if due_date < today:
        return Status("overdue", days_overdue=(today - due_date).days)
    return Status("received" if state == "received" else "expected")
