"""Advance coverage allocation and effective cost (FR-004c, research R7).

One payment covers several consecutive periods. Allocations are rounded down to two places
and the rounding remainder goes on the last paid period, so they always add up to the payment.
Free periods (an offer such as "pay 11 months, get 1 free") are the last periods and carry zero.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal

TWO = Decimal("0.01")


class OfferMismatch(ValueError):
    pass


@dataclass(frozen=True)
class Allocation:
    amount: Decimal
    is_free_period: bool


def effective_per_period(total: Decimal, periods: int) -> Decimal:
    return (total / periods).quantize(TWO, rounding=ROUND_HALF_UP)


def allocate(
    total: Decimal,
    periods: int,
    offer_paid_periods: int | None = None,
    offer_free_periods: int | None = None,
) -> list[Allocation]:
    if periods < 2:
        raise ValueError("Advance coverage spans at least two periods")
    free = offer_free_periods or 0
    paid = periods - free
    if offer_paid_periods is not None and offer_paid_periods != paid:
        raise OfferMismatch("Paid and free periods must add up to the periods covered")
    if free < 0 or paid < 1:
        raise OfferMismatch("An offer needs at least one paid period")
    share = (total / paid).quantize(TWO, rounding=ROUND_DOWN)  # never overshoots the payment
    amounts = [share] * paid
    amounts[-1] = total - share * (paid - 1)  # remainder on the last paid period
    return [Allocation(a, False) for a in amounts] + [Allocation(Decimal("0.00"), True)] * free
