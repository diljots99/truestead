"""Investments as a net-worth contributor: valued at the latest price, else Unknown."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from pfm.common.networth_contract import Kind, Side, UnknownReason
from pfm.investments.application import metals, ports
from pfm.investments.application.networth_adapter import InvestmentsContributor
from pfm.investments.infrastructure.models import Holding
from tests.integration.investments.conftest import D, dec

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


def test_liquid_fund_and_sgb_and_silver_lines(
    buy: Any, make_holding: Any, make_instrument: Any
) -> None:
    liquid = make_instrument(official_category="Debt Scheme - Liquid Fund")
    buy(make_holding(instrument_id=liquid.id), D(2026, 1, 12), "1", "10")
    sgb = make_instrument(
        kind="sgb_series",
        identifier_type="isin",
        identifier="IN9",
        maturity_date=D(2030, 1, 1),
    )
    held = make_holding(kind="sgb", instrument_id=sgb.id, display_name="SGB")
    buy(held, D(2026, 1, 12), "1", "10")
    silver = make_instrument(
        kind="bullion_rate_basis",
        identifier_type="isin",
        identifier="DS9",
        official_category="Digital silver",
    )
    held = make_holding(kind="digital_metal", instrument_id=silver.id, display_name="DS")
    buy(held, D(2026, 1, 12), "1", "10")
    found = {i.kind: i for i in items()}
    assert set(found) == {Kind.LIQUID_FUND, Kind.SGB, Kind.SILVER}
    assert found[Kind.SGB].maturity_date == D(2030, 1, 1)
    assert items(D(2025, 12, 31)) == []  # shares exist, nothing bought yet


def test_physical_gold_bought_and_sold(actor: Any, audit: Any, people: dict[str, Any]) -> None:
    item = metals.create_item(
        actor,
        audit,
        metal="gold",
        description="Bangle",
        weight_grams=dec("10"),
        purity="22K",
        holders=[(people["owner"], dec(100), None)],
        effective_from=D(2024, 1, 1),
        purchase_date=D(2024, 1, 2),
        cost=dec("60000"),
    )
    (found,) = items()
    assert (found.kind, found.value_inr) == (Kind.GOLD_PHYSICAL, None)
    assert items(D(2024, 1, 1)) == []
    metals.sell(actor, audit, item, D(2024, 7, 1), dec("70000"))
    assert items() == []
    metals.create_item(
        actor,
        audit,
        metal="silver",
        description="Coins",
        weight_grams=dec("5"),
        purity="999",
        holders=[(people["owner"], dec(100), None)],
        effective_from=D(2024, 1, 1),
    )
    assert [i.kind for i in items()] == [Kind.SILVER]  # no purchase date recorded


def test_foreign_holding_needs_a_rate(
    buy: Any, make_holding: Any, make_instrument: Any, make_price: Any
) -> None:
    class Rates:
        def rate_on(self, currency: str, on: Any) -> Any:
            return dec("80")

    inst = make_instrument(
        kind="foreign_stock", identifier_type="ticker", identifier="XYZ", currency="USD"
    )
    held = make_holding(
        kind="foreign_stock_etf", instrument_id=inst.id, currency="USD", display_name="US"
    )
    buy(held, D(2026, 1, 12), "10", "100")
    make_price(inst, D(2026, 11, 27), "120")
    (item,) = items()
    assert item.unknown_reason is UnknownReason.NO_EXCHANGE_RATE
    keep = ports.fx_rates()
    ports.set_fx_rates(Rates())
    try:
        (item,) = items()
        assert (item.value_inr, item.native_value) == (Decimal("96000.00"), Decimal("1200.00"))
    finally:
        ports.set_fx_rates(keep)


def test_closed_holding_without_a_value_is_not_listed(
    make_holding: Any, people: dict[str, Any]
) -> None:
    holding = make_holding(kind="epf", instrument_id=None, display_name="EPF")
    (item,) = items()
    assert (item.kind, item.value_inr) == (Kind.EPF, None)
    Holding.objects.filter(id=holding.id).update(state="closed")
    assert items() == []
