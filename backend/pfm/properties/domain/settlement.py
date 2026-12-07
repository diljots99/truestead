"""Deposit settlement (research R7). Deductions plus refund equal the held amount exactly;
deductions above the deposit leave the remainder as an amount the tenant owes."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal


class SettlementError(ValueError):
    pass


@dataclass(frozen=True)
class Deduction:
    kind: str  # cost | arrears | recharge | other
    amount: Decimal
    link_id: str | None = None


@dataclass(frozen=True)
class Settlement:
    held: Decimal
    deductions: tuple[Deduction, ...]  # as applied against the deposit (capped at what is held)
    refund: Decimal
    shortfall: Decimal  # owed by the tenant beyond the deposit

    @property
    def released(self) -> Decimal:
        return sum((d.amount for d in self.deductions), Decimal(0)) + self.refund


def settle_deposit(held: Decimal, deductions: Sequence[Deduction]) -> Settlement:
    if held < 0:
        raise SettlementError("The deposit held cannot be negative")
    if any(d.amount <= 0 for d in deductions):
        raise SettlementError("Every deduction must be above zero")
    remaining = held
    applied: list[Deduction] = []
    shortfall = Decimal(0)
    for d in deductions:
        take = min(remaining, d.amount)
        if take > 0:
            applied.append(Deduction(d.kind, take, d.link_id))
        shortfall += d.amount - take
        remaining -= take
    return Settlement(held, tuple(applied), remaining, shortfall)
