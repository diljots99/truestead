"""Arrears ageing (research R6): buckets by days since the due date; they partition the overdue."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

BUCKETS = ("0-30", "31-60", "61-90", "over-90")


@dataclass(frozen=True)
class Overdue:
    due_date: date
    outstanding: Decimal


def bucket_for(days_overdue: int) -> str:
    if days_overdue <= 30:
        return "0-30"
    if days_overdue <= 60:
        return "31-60"
    if days_overdue <= 90:
        return "61-90"
    return "over-90"


def age_arrears(items: Sequence[Overdue], today: date) -> dict[str, Decimal]:
    """Only items past their due date count; the buckets always add up to the overdue total."""
    out = {b: Decimal("0.00") for b in BUCKETS}
    for item in items:
        days = (today - item.due_date).days
        if days > 0 and item.outstanding > 0:
            out[bucket_for(days)] += item.outstanding
    return out
