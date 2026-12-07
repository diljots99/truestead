"""Utility billing (research R9, OQ-1): units = closing - opening; amount = units x rate."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from pfm.common.allocation import allocate_fairly
from pfm.common.money import Money
from pfm.properties.domain.money import paise, rate4


class UtilityError(ValueError):
    pass


@dataclass(frozen=True)
class UtilityLine:
    opening: Decimal
    closing: Decimal
    units: Decimal
    rate: Decimal
    amount: Decimal
    estimated: bool = False


def units_used(opening: Decimal, closing: Decimal) -> Decimal:
    if closing < opening:
        raise UtilityError("The new reading is lower than the last one; record a meter change")
    return closing - opening


def derive_rate(bill_total: Decimal, owner_borne_fixed: Decimal, main_units: Decimal) -> Decimal:
    """Rate = (main bill total - owner-borne fixed charges) / main-meter units, 4 places."""
    if main_units <= 0:
        raise UtilityError("The main meter shows no units, so no rate can be derived")
    if owner_borne_fixed < 0 or owner_borne_fixed > bill_total:
        raise UtilityError("Owner-borne charges must be between zero and the bill total")
    return rate4((bill_total - owner_borne_fixed) / main_units)


def bill_utility(
    opening: Decimal, closing: Decimal, rate: Decimal, estimated: bool = False
) -> UtilityLine:
    if rate < 0:
        raise UtilityError("The rate cannot be negative")
    units = units_used(opening, closing)
    return UtilityLine(opening, closing, units, rate, paise(units * rate), estimated)


def allocate_shared(
    total: Decimal, weights: Sequence[Decimal], currency: str = "INR"
) -> list[Decimal]:
    """Split a shared-meter charge so the parts equal the total exactly."""
    if not weights:
        raise UtilityError("A shared meter needs at least one unit to bill")
    return [p.amount for p in allocate_fairly(Money(total, currency), list(weights)).parts]
