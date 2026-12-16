"""Investments as a net-worth contributor: valued at the latest price, else Unknown."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from pfm.common.networth_contract import Kind, Side, UnknownReason
from pfm.investments.application.networth_adapter import InvestmentsContributor
from tests.integration.investments.conftest import D

pytestmark = pytest.mark.django_db
DAY = D(2026, 11, 30)


def items(day: Any = DAY, who: Any = None) -> list[Any]:
    return InvestmentsContributor().positions([day], None, who)[day]


def test_priced_holding_is_counted_at_its_value_with_cost(
    buy: Any, make_holding: Any, make_price: Any, fund: Any
) -> None:
    holding = make_holding()
    buy(holding, D(2026, 1, 12), "100", "10")
    make_price(fund, D(2026, 11, 27), "12.5")
    (item,) = items()
    assert (item.side, item.kind, item.value_inr, item.cost_inr) == (
        Side.ASSET,
        Kind.MUTUAL_FUND,
        Decimal("1250.00"),
        Decimal("1000.00"),
    )
    assert sum(s.responsibility_inr for s in item.shares) == item.value_inr
    assert items(D(2019, 1, 1)) == []  # nothing recorded that early


def test_holding_without_a_price_is_unknown_never_cost(
    buy: Any, make_holding: Any, people: dict[str, Any]
) -> None:
    buy(make_holding(), D(2026, 1, 12), "100", "10")
    (item,) = items()
    assert item.value_inr is None
    assert item.unknown_reason is UnknownReason.NO_PUBLISHED_PRICE
    assert items(who=people["spouse"]) == []
    assert Kind.EPF in InvestmentsContributor().coverage().kinds
