"""Payment allocation, oldest first (research R4). Pure.

A received amount is applied across a tenancy's open items. The only ordering the spec fixes is
"oldest unpaid month first"; within one period the order is recharges, late fees, then rent.
Surplus becomes advance rent. The applied total never exceeds the payment.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

KIND_ORDER = {"recharge": 0, "late_fee": 1, "rent": 2}


@dataclass(frozen=True)
class OpenItem:
    item_id: str
    kind: str  # rent | recharge | late_fee
    period: date
    due_date: date
    outstanding: Decimal


@dataclass(frozen=True)
class Applied:
    item_id: str
    amount: Decimal


@dataclass(frozen=True)
class AllocationResult:
    applied: tuple[Applied, ...]
    advance: Decimal


def allocate_payment(payment: Decimal, open_items: Sequence[OpenItem]) -> AllocationResult:
    if payment < 0:
        raise ValueError("A payment cannot be negative")
    ordered = sorted(
        (i for i in open_items if i.outstanding > 0),
        key=lambda i: (i.period, i.due_date, KIND_ORDER.get(i.kind, 9), i.item_id),
    )
    left = payment
    applied: list[Applied] = []
    for item in ordered:
        if left <= 0:
            break
        take = min(left, item.outstanding)
        applied.append(Applied(item.item_id, take))
        left -= take
    return AllocationResult(tuple(applied), left)


def rent_status(
    amount: Decimal,
    received: Decimal,
    due_date: date,
    today: date,
    grace_days: int,
    waived: bool = False,
) -> str:
    """Computed on read; never stored (data-model.md PaymentAllocation)."""
    if waived:
        return "waived"
    if received >= amount:
        return "paid_in_advance" if due_date > today else "received"
    if received > 0:
        return "partly_received"
    return "overdue" if (today - due_date).days > grace_days else "expected"
