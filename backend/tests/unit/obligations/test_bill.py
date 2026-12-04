"""T043: bill totals check and masking."""

from __future__ import annotations

from decimal import Decimal as Dec

from pfm.obligations.domain.bill import bill_status, components_total, mask_number, reconciles


def test_components_total_and_reconcile() -> None:
    assert components_total(None, None, None, None, None) is None
    total = components_total(Dec(100), Dec(900), Dec(90), Dec(40), Dec(50))
    assert total == Dec(1100)
    assert reconciles(Dec(1100), total)
    assert not reconciles(Dec(1000), total)
    assert reconciles(Dec(5), None)


def test_status() -> None:
    assert bill_status(Dec(10), Dec(11), trusted=True) == "needs_review"
    assert bill_status(Dec(10), Dec(10), trusted=True) == "read"
    assert bill_status(Dec(10), None, trusted=False) == "confirmed"


def test_mask_number_shows_only_the_last_four() -> None:
    assert mask_number("1234 5678 9012") == "********9012"
    assert mask_number("12345") == "***2345"
    assert mask_number("123") == "***"
