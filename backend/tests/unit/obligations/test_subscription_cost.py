"""T129: annualised cost per frequency."""

from __future__ import annotations

from decimal import Decimal as Dec

import pytest

from pfm.obligations.domain.subscription_cost import annualised, periods_per_year


@pytest.mark.parametrize(
    ("kind", "n", "price", "expected"),
    [
        ("weekly", None, "10", "520.00"),
        ("monthly", None, "199", "2388.00"),
        ("quarterly", None, "500", "2000.00"),
        ("half_yearly", None, "1000", "2000.00"),
        ("yearly", None, "1499", "1499.00"),
        ("one_off", None, "50", "50.00"),
        ("every_n_months", 3, "500", "2000.00"),
        ("every_n_months", 5, "100", "240.00"),
    ],
)
def test_annualised(kind, n, price, expected) -> None:
    assert annualised(Dec(price), kind, n) == Dec(expected)


def test_every_n_months_needs_an_interval() -> None:
    with pytest.raises(ValueError, match="interval"):
        periods_per_year("every_n_months", None)
