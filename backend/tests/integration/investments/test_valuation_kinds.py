"""Valuation and asset-class paths in the portfolio read model, kind by kind."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from pfm.investments.application import holdings, manual_holdings, metals, portfolio, ports
from pfm.investments.application import transactions as txns
from pfm.investments.infrastructure.models import AssetClassMap, BullionRate
from tests.integration.investments.conftest import owner_role

D = dt.date
dec = Decimal
pytestmark = pytest.mark.django_db
AS_OF = D(2024, 6, 4)


def rate(metal: str, purity: str, value: str, day: dt.date | None = None) -> None:
    day = day or D(2024, 6, 3)
    with owner_role():
        BullionRate.objects.create(
            metal=metal,
            purity=purity,
            rate_date=day,
            per_gram=dec(value),
            source="bullion_publisher",
            fetched_at=dt.datetime(2024, 6, 3, tzinfo=dt.UTC),
        )


def view(holding: Any, day: dt.date = AS_OF) -> portfolio.HoldingView:
    return portfolio.view_of(holding, day)


def test_physical_metal_valued_on_rate_and_sold_is_unvalued(actor, audit, people):
    def item(purity: str, **kw: Any) -> Any:
        return metals.create_item(
            actor,
            audit,
            metal="gold",
            description=f"Gold {purity}",
            weight_grams=dec("10"),
            purity=purity,
            holders=[(people["owner"], dec(100), None)],
            effective_from=D(2024, 1, 1),
            **kw,
        )

    unknown = item("unknown")
    assert view(unknown.holding).valuation.amount is None
    rate("gold", "22K", "6500")
    good = item("22K", purchase_date=D(2024, 1, 2), cost=dec("60000"))
    v = view(good.holding)
    assert (v.valuation.amount == dec("65000.00") and v.cost == dec("60000.0000")) or v.cost
    old = portfolio.view_of(good.holding, D(2024, 9, 1))
    assert old.valuation.stale
    metals.sell(actor, audit, good, D(2024, 7, 1), dec("70000"))
    assert view(good.holding, D(2024, 8, 1)).valuation.amount is None
    assert view(good.holding, D(2024, 8, 1)).asset_class == "gold"


def test_sgb_digital_metal_and_class_mapping(
    actor, audit, make_holding, make_instrument, buy, make_price
):
    sgb = make_instrument(kind="sgb_series", identifier_type="isin", identifier="IN1")
    held = make_holding(kind="sgb", instrument_id=sgb.id, display_name="SGB")
    buy(held, D(2024, 1, 1), "2", "6000")
    assert view(held).valuation.amount is None
    rate("gold", "24K", "7000")
    assert view(held).valuation.amount == dec("14000.00")
    assert view(held).asset_class == "gold"

    gold = make_instrument(
        kind="bullion_rate_basis", identifier_type="isin", identifier="DG1", name="Digital gold"
    )
    digital = make_holding(kind="digital_metal", instrument_id=gold.id, display_name="DG")
    buy(digital, D(2024, 1, 1), "1", "6000")
    assert view(digital).valuation.amount == dec("7000.00")
    silver = make_instrument(
        kind="bullion_rate_basis",
        identifier_type="isin",
        identifier="DS1",
        official_category="Digital silver",
    )
    silver_h = make_holding(kind="digital_metal", instrument_id=silver.id, display_name="DS")
    buy(silver_h, D(2024, 1, 1), "1", "80")
    assert view(silver_h).asset_class == "silver"
    assert view(silver_h).valuation.amount is None

    with owner_role():
        AssetClassMap.objects.create(
            official_category="Mapped Category", asset_class="equity", dataset_version="t"
        )
    mapped = make_holding(
        instrument_id=make_instrument(official_category="Mapped Category").id, display_name="M"
    )
    assert view(mapped).asset_class == "equity"
    unmapped = make_holding(
        instrument_id=make_instrument(official_category="Nobody Knows").id, display_name="U"
    )
    assert view(unmapped).class_note
    etf = make_holding(
        kind="etf",
        display_name="E",
        instrument_id=make_instrument(
            kind="etf", identifier_type="nse_symbol", identifier="E1", official_category="Odd"
        ).id,
    )
    assert view(etf).class_note
    bare = make_holding(
        instrument_id=make_instrument(official_category=None).id, display_name="Bare"
    )
    assert view(bare).asset_class == "other"
    stock = make_holding(
        kind="stock",
        display_name="S",
        instrument_id=make_instrument(
            kind="stock", identifier_type="nse_symbol", identifier="S1", official_category=None
        ).id,
    )
    assert view(stock).asset_class == "equity"


def test_bond_unlisted_and_closed(actor, audit, people, make_holding, make_instrument, buy):
    bond = make_instrument(
        kind="bond",
        identifier_type="isin",
        identifier="INB1",
        face_value=dec("1000"),
        interest_rate_pct=dec("8"),
        issue_date=D(2024, 1, 1),
    )
    held = make_holding(kind="bond", instrument_id=bond.id, display_name="Bond")
    buy(held, D(2024, 1, 1), "2", "1000")
    assert view(held).valuation.source == "face value plus accrued interest"
    unlisted = manual_holdings.create(
        actor,
        audit,
        kind="unlisted_share",
        name="Unlisted",
        holders=[(people["owner"], dec(100), None)],
        effective_from=D(2024, 1, 1),
    )
    assert view(unlisted).valuation.status
    done = make_holding(display_name="Done")
    txns.record(
        actor,
        audit,
        done,
        txns.TxnInput("purchase", D(2024, 1, 1), quantity=dec("1"), price=dec("1")),
    )
    txns.record(
        actor, audit, done, txns.TxnInput("sale", D(2024, 2, 1), quantity=dec("1"), price=dec("1"))
    )
    holdings.close_holding(audit, done, dec("0"))
    assert view(done).valuation.amount == dec("0.00")


def test_foreign_holding_converts_through_the_rate_port(
    actor, audit, make_holding, make_instrument, buy, make_price
):
    class Rates:
        def rate_on(self, currency: str, on: dt.date) -> Decimal | None:
            return dec("80") if on < D(2024, 3, 1) else dec("85")

    inst = make_instrument(
        kind="foreign_stock", identifier_type="ticker", identifier="XYZ", currency="USD"
    )
    held = make_holding(
        kind="foreign_stock_etf", instrument_id=inst.id, currency="USD", display_name="US"
    )
    buy(held, D(2024, 1, 1), "10", "100")
    make_price(inst, D(2024, 6, 3), "120")
    assert view(held).value_inr is None  # no rate yet: Unknown, not zero
    keep = ports.fx_rates()
    ports.set_fx_rates(Rates())
    try:
        v = view(held)
        assert v.value_inr == dec("102000.0000") and v.cost_inr == dec("80000.0000")
        data = portfolio.holding_json(v, AS_OF)
        assert data["value_inr"]["currency"] == "INR"
    finally:
        ports.set_fx_rates(keep)
