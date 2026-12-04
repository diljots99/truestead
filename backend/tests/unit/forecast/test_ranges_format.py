from decimal import Decimal

import pytest

from pfm.forecast.domain import format as f
from pfm.forecast.domain import ranges as r


def test_history_range_uses_last_three_occurrences():
    typical, low, high = r.history_range([Decimal(1), Decimal(10), Decimal(20), Decimal(30)])
    assert (typical, low, high) == (20, 10, 30)
    with pytest.raises(ValueError):
        r.history_range([])


def test_widening_and_scaled():
    assert r.widening([Decimal(1), Decimal(0)], [Decimal(2), Decimal(3)])
    assert not r.widening([Decimal(1), Decimal(2)], [Decimal(3), Decimal(3)])
    assert r.scaled(Decimal(10), Decimal(100), Decimal(50)) == 5
    assert r.scaled(Decimal(10), Decimal(0), Decimal(5)) == 0


@pytest.mark.parametrize(
    ("amount", "currency", "text"),
    [
        (Decimal(192000), "INR", "₹1,92,000"),
        (Decimal("4500.5"), "INR", "₹4,500.50"),
        (Decimal(-12), "INR", "-₹12"),
        (Decimal(1234567), "INR", "₹12,34,567"),
        (Decimal(999), "USD", "USD 999"),
        (Decimal(0), "INR", "₹0"),
    ],
)
def test_indian_money_text(amount, currency, text):
    assert f.money_text(amount, currency) == text
