"""Lots and lot allocations: derived read models, never stored as a position (data-model.md)."""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

FOUR_PLACES = Decimal("0.0001")
ZERO = Decimal(0)


def money4(value: Decimal) -> Decimal:
    """Round to the ledger's four decimals (half up). Applied only at the final step of a figure."""
    return value.quantize(FOUR_PLACES, rounding=ROUND_HALF_UP)


@dataclass
class Lot:
    """A purchase (or bonus) not yet fully sold. `cost` is the remaining cost of `units`."""

    origin_id: uuid.UUID
    acquired_on: dt.date
    original_units: Decimal
    units: Decimal
    cost: Decimal
    bonus: bool = False

    @property
    def unit_cost(self) -> Decimal:
        return self.cost / self.units if self.units else ZERO

    def holding_period_days(self, on: dt.date) -> int:
        return (on - self.acquired_on).days


@dataclass(frozen=True)
class LotAllocationPreview:
    """The part of one sale taken from one lot (persisted only when the sale is posted)."""

    sale_id: uuid.UUID
    origin_id: uuid.UUID
    acquired_on: dt.date
    sold_on: dt.date
    units: Decimal
    cost: Decimal
    proceeds: Decimal

    @property
    def gain(self) -> Decimal:
        return self.proceeds - self.cost

    @property
    def holding_period_days(self) -> int:
        return (self.sold_on - self.acquired_on).days


@dataclass
class Position:
    lots: list[Lot] = field(default_factory=list)
    allocations: list[LotAllocationPreview] = field(default_factory=list)

    @property
    def quantity(self) -> Decimal:
        return sum((lot.units for lot in self.lots), ZERO)

    @property
    def cost(self) -> Decimal:
        return sum((lot.cost for lot in self.lots), ZERO)

    @property
    def realised_gain(self) -> Decimal:
        return sum((a.gain for a in self.allocations), ZERO)
