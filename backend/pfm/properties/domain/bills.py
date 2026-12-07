"""Tenant bill totals: a total equals the sum of its lines, and lines cannot change after issue."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

LINE_KINDS = ("rent", "utility", "reimbursement", "late_fee", "adjustment", "other")


class BillError(ValueError):
    pass


@dataclass(frozen=True)
class Line:
    kind: str
    amount: Decimal
    description: str = ""


def bill_total(lines: Sequence[Line]) -> Decimal:
    if not lines:
        raise BillError("A bill needs at least one line")
    for line in lines:
        if line.kind not in LINE_KINDS:
            raise BillError("Unknown line kind")
    return sum((line.amount for line in lines), Decimal("0.00"))


def check_issue(total: Decimal, lines: Sequence[Line]) -> None:
    if total != bill_total(lines):
        raise BillError("The bill total does not equal the sum of its lines")
    if total < 0:
        raise BillError("A bill cannot total less than zero")
