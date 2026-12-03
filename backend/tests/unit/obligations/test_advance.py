"""T041: advance coverage allocation."""

from __future__ import annotations

from decimal import Decimal as Dec

import pytest

from pfm.obligations.domain.advance import OfferMismatch, allocate, effective_per_period


def test_even_split_over_six_months() -> None:
    parts = allocate(Dec("27000.00"), 6)
    assert [p.amount for p in parts] == [Dec("4500.00")] * 6
    assert not any(p.is_free_period for p in parts)


def test_offer_with_one_free_period() -> None:
    parts = allocate(Dec("10989.00"), 12, offer_paid_periods=11, offer_free_periods=1)
    assert sum(p.amount for p in parts) == Dec("10989.00")
    assert parts[-1].is_free_period and parts[-1].amount == Dec("0.00")
    assert effective_per_period(Dec("10989.00"), 12) == Dec("915.75")


def test_remainder_goes_on_the_last_paid_period() -> None:
    parts = allocate(Dec("100.00"), 3)
    assert [p.amount for p in parts] == [Dec("33.33"), Dec("33.33"), Dec("33.34")]
    assert sum(p.amount for p in parts) == Dec("100.00")


def test_refusals() -> None:
    with pytest.raises(ValueError, match="two periods"):
        allocate(Dec(10), 1)
    with pytest.raises(OfferMismatch):
        allocate(Dec(10), 12, offer_paid_periods=10, offer_free_periods=1)
    with pytest.raises(OfferMismatch):
        allocate(Dec(10), 2, offer_free_periods=2)
    with pytest.raises(OfferMismatch):
        allocate(Dec(10), 3, offer_free_periods=-1)
