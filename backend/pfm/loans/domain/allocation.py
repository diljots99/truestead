"""Splitting a payment into principal, interest and charges (research R4, R19)."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal

from pfm.loans.domain.amortisation import period_interest


class AllocationError(ValueError):
    pass


@dataclass(frozen=True)
class Split:
    principal: Decimal
    interest: Decimal
    charges: Decimal

    @property
    def total(self) -> Decimal:
        return self.principal + self.interest + self.charges


def check_split(total: Decimal, split: Split) -> Split:
    """The parts are not negative and add up to the payment, exactly."""
    if min(split.principal, split.interest, split.charges) < 0:
        raise AllocationError("A part of a payment can't be negative")
    if split.total != total:
        raise AllocationError("The parts must add up to the payment")
    return split


def split_by_schedule(
    total: Decimal,
    *,
    opening: Decimal,
    annual_rate: Decimal,
    method: str,
    last_date: dt.date,
    paid_on: dt.date,
    charges: Decimal = Decimal(0),
) -> Split:
    """The platform's own split (status Derived): interest for the period on the opening
    outstanding, the rest principal. A payment smaller than the interest is all interest."""
    after_charges = total - charges
    if after_charges < 0:
        raise AllocationError("The charges are more than the payment")
    interest = min(period_interest(opening, annual_rate, method, last_date, paid_on), after_charges)
    principal = min(after_charges - interest, opening)
    interest += after_charges - interest - principal  # anything above the balance is interest
    return check_split(total, Split(principal, interest, charges))


def interest_first(total: Decimal, accrued_interest: Decimal) -> Split:
    """A private loan's repayment: interest due first, then principal (R19)."""
    interest = min(total, max(accrued_interest, Decimal(0)))
    return Split(total - interest, interest, Decimal(0))
