"""UPI aggregation: totals by payee, UPI ID, category and account (research R20, FR-033)."""

from __future__ import annotations

import uuid
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class UpiTxn:
    entry_id: uuid.UUID
    amount: Decimal  # negative: money out, positive: money in
    payee_id: uuid.UUID | None
    payee_name: str
    vpa: str
    category_id: uuid.UUID | None
    account_id: uuid.UUID | None
    is_person: bool
    own_transfer: bool = False


def totals(txns: list[UpiTxn]) -> dict[str, Decimal]:
    real = [t for t in txns if not t.own_transfer]
    out = sum((-t.amount for t in real if t.amount < 0), Decimal(0))
    inflow = sum((t.amount for t in real if t.amount > 0), Decimal(0))
    return {
        "outflow": out,
        "inflow": inflow,
        "net": inflow - out,
        "own_transfers": sum((abs(t.amount) for t in txns if t.own_transfer), Decimal(0)),
        "people": sum((abs(t.amount) for t in real if t.is_person), Decimal(0)),
        "merchants": sum((abs(t.amount) for t in real if not t.is_person), Decimal(0)),
    }


def breakdown(txns: list[UpiTxn], by: str) -> list[dict[str, object]]:
    """Group the non-transfer UPI lines; every group total sums to the overall UPI total."""
    keyf = {
        "payee": lambda t: (str(t.payee_id) if t.payee_id else "", t.payee_name or "Unknown"),
        "vpa": lambda t: (t.vpa or "", t.vpa or "No UPI ID"),
        "category": lambda t: (str(t.category_id) if t.category_id else "", ""),
        "account": lambda t: (str(t.account_id) if t.account_id else "", ""),
    }[by]
    groups: dict[tuple[str, str], list[Decimal]] = defaultdict(
        lambda: [Decimal(0), Decimal(0), Decimal(0)]
    )
    for t in txns:
        if t.own_transfer:
            continue
        g = groups[keyf(t)]  # type: ignore[no-untyped-call]
        g[0 if t.amount < 0 else 1] += abs(t.amount)
        g[2] += 1
    rows = [
        {"key": k[0], "label": k[1], "outflow": str(v[0]), "inflow": str(v[1]), "count": int(v[2])}
        for k, v in groups.items()
    ]
    return sorted(rows, key=lambda r: -Decimal(str(r["outflow"])))
