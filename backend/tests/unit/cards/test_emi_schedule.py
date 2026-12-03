from decimal import Decimal

import pytest

from pfm.cards.domain import emi


def test_twelve_months_at_15_percent_on_60000():
    rows = emi.schedule(Decimal("60000.00"), Decimal("15"), 12)
    assert len(rows) == 12
    assert emi.monthly_instalment(Decimal("60000.00"), Decimal("15"), 12) == Decimal("5415.50")
    assert rows[0].interest_part == Decimal("750.00")
    assert rows[-1].remaining_after == 0
    assert sum(r.principal_part for r in rows) == Decimal("60000.00")


def test_zero_rate_splits_evenly_and_last_absorbs_residue():
    rows = emi.schedule(Decimal("1000.00"), Decimal("0"), 3)
    assert [r.principal_part for r in rows] == [
        Decimal("333.33"),
        Decimal("333.33"),
        Decimal("333.34"),
    ]


def test_tenure_must_be_positive():
    with pytest.raises(ValueError):
        emi.monthly_instalment(Decimal(100), Decimal(10), 0)


def test_remaining_principal_and_count():
    assert emi.remaining_principal(Decimal("60000"), [Decimal("4665.37")] * 3) == Decimal(
        "46003.89"
    )
    assert emi.remaining_principal(Decimal("100"), [Decimal("150")]) == 0
    assert emi.instalments_remaining(12, 3) == 9
    assert emi.instalments_remaining(None, 3) is None
    assert emi.instalments_remaining(2, 5) == 0
