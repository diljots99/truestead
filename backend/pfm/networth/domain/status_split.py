"""How proven the headline is: amounts by fact status, absolute values (FR-007)."""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from pfm.common.networth_contract import FactStatus, ValuedItem


@dataclass(frozen=True)
class StatusSplit:
    verified: Decimal = Decimal(0)
    derived: Decimal = Decimal(0)
    inferred: Decimal = Decimal(0)
    estimated: Decimal = Decimal(0)
    unknown_count: int = 0

    @property
    def total(self) -> Decimal:
        return self.verified + self.derived + self.inferred + self.estimated


def status_split(items: Iterable[ValuedItem], basis: str, person: uuid.UUID | None) -> StatusSplit:
    """An estimated item counts as estimated whatever its F01 status (research R6)."""
    buckets = {
        "verified": Decimal(0),
        "derived": Decimal(0),
        "inferred": Decimal(0),
        "estimated": Decimal(0),
    }
    unknown = 0
    for item in items:
        amount = item.amount_for(basis, person)
        if amount is None:
            unknown += 1
            continue
        key = "estimated" if item.estimated else item.fact_status.value.lower()
        buckets[key] += abs(amount)
    return StatusSplit(unknown_count=unknown, **buckets)


__all__ = ["FactStatus", "StatusSplit", "status_split"]
