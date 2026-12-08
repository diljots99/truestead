"""A sale's cost comes from lots to four places; the ledger takes the currency's two."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

pytestmark = pytest.mark.django_db


def test_a_part_sale_whose_cost_has_fractions_of_a_paisa_posts(
    make_holding: Any, buy: Any, sell: Any
) -> None:
    holding = make_holding()
    # one unit of three costs 33.3333, which the ledger cannot hold as it is
    buy(holding, dt.date(2024, 1, 1), "3", "33.33", gross_amount=Decimal("100.00"))
    sold = sell(holding, dt.date(2024, 6, 1), "1", "40", gross_amount=Decimal("40.00"))
    assert sold.journal_entry_id is not None
