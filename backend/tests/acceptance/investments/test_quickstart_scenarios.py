"""Quickstart scenarios 2, 4, 5 and 7 as automated checks (T052, T078, T087, T106)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pytest
from django.core.management import call_command

from pfm.investments.application import allocation, errors, metals, portfolio
from pfm.investments.domain import returns as rets
from pfm.investments.domain.cashflows import CashFlow
from pfm.investments.infrastructure.models import BullionRate
from tests.integration.investments.conftest import *  # noqa: F403
from tests.integration.investments.conftest import owner_role

D = dt.date
dec = Decimal
pytestmark = pytest.mark.django_db


def test_scenario_2_value_cost_and_sources(
    actor, make_holding, make_instrument, make_price, fund, buy
):
    holding = make_holding()
    buy(holding, D(2026, 1, 5), "1234.567", "40")
    make_price(fund, D(2026, 11, 27), "45.6789")
    fresh = portfolio.view_of(holding, D(2026, 11, 28))
    assert fresh.valuation.amount == dec("56393.66")
    assert fresh.valuation.source == "amfi" and not fresh.valuation.stale
    stale = portfolio.view_of(holding, D(2026, 12, 7))  # six working days later
    assert stale.valuation.stale and stale.valuation.value_date == D(2026, 11, 27)
    bare = make_holding(instrument_id=make_instrument().id, display_name="No price")
    assert portfolio.view_of(bare, D(2026, 11, 28)).valuation.amount is None
    summary = portfolio.portfolio_summary(actor, D(2026, 11, 28))
    assert summary["unvalued_count"] >= 1
    assert summary == portfolio.portfolio_summary(actor, D(2026, 11, 28))  # repeatable (SC-006)
    assert summary["total_cost"] != summary["total_value"]  # never merged into one figure


def test_scenario_4_cagr_over_three_years():
    result = rets.cagr(dec("100000"), dec("140000"), D(2023, 1, 1), D(2025, 12, 31))
    assert result.rate is not None and f"{result.rate * 100:.2f}" == "11.87"
    sip = [CashFlow(D(2024, m, 5), dec("-5000")) for m in range(1, 13)]
    sip.append(CashFlow(D(2025, 1, 5), dec("66000")))
    assert rets.xirr(sip).rate is not None


def test_scenario_5_gold_value_cost_pledge_and_unknown_purity(actor, audit, people):
    with owner_role():
        for metal, purity, rate in (("gold", "22K", "7150"), ("silver", "999", "95")):
            BullionRate.objects.create(
                metal=metal,
                purity=purity,
                rate_date=D(2026, 11, 27),
                per_gram=dec(rate),
                source="bullion_publisher",
                fetched_at=dt.datetime(2026, 11, 28, tzinfo=dt.UTC),
            )
    holders = [(people["owner"], dec(100), None)]
    jewellery = metals.create_item(
        actor,
        audit,
        metal="gold",
        description="Jewellery",
        weight_grams=dec("40"),
        purity="22K",
        holders=holders,
        effective_from=D(2026, 1, 1),
        purchase_date=D(2026, 1, 2),
        cost=dec("240000"),
        making_charges=dec("18000"),
    )
    day = D(2026, 11, 28)
    view = portfolio.view_of(jewellery.holding, day)
    assert view.valuation.amount == dec("286000.00") and view.cost == dec("240000.0000")
    metals.pledge(audit, jewellery, __import__("uuid").uuid4(), D(2026, 11, 1))
    with pytest.raises(errors.ItemPledged):
        metals.sell(actor, audit, jewellery, D(2026, 11, 20), dec("1"))
    silver = metals.create_item(
        actor,
        audit,
        metal="silver",
        description="Bars",
        weight_grams=dec("100"),
        purity="999",
        holders=holders,
        effective_from=D(2026, 1, 1),
    )
    assert portfolio.view_of(silver.holding, day).valuation.amount == dec("9500.00")
    unknown = metals.create_item(
        actor,
        audit,
        metal="silver",
        description="Spoons",
        weight_grams=dec("100"),
        purity="unknown",
        holders=holders,
        effective_from=D(2026, 1, 1),
    )
    assert portfolio.view_of(unknown.holding, day).valuation.amount is None


def test_scenario_7_allocation_percentages_and_target(
    actor, audit, people, make_holding, make_instrument, buy, make_price, fund
):
    call_command("load_investment_reference")
    day = D(2026, 11, 28)
    equity = make_holding(display_name="Equity")
    buy(equity, D(2026, 1, 5), "1000", "500")
    make_price(fund, D(2026, 11, 27), "600")
    debt_fund = make_instrument(official_category="Debt Scheme - Corporate Bond Fund")
    debt = make_holding(instrument_id=debt_fund.id, display_name="Debt")
    buy(debt, D(2026, 1, 5), "2000", "90")
    make_price(debt_fund, D(2026, 11, 27), "100")
    with owner_role():
        BullionRate.objects.create(
            metal="gold",
            purity="22K",
            rate_date=D(2026, 11, 27),
            per_gram=dec("7150"),
            source="bullion_publisher",
            fetched_at=dt.datetime(2026, 11, 28, tzinfo=dt.UTC),
        )
    metals.create_item(
        actor,
        audit,
        metal="gold",
        description="Jewellery",
        weight_grams=dec("40"),
        purity="22K",
        holders=[(people["owner"], dec(100), None)],
        effective_from=D(2026, 1, 1),
    )
    deposits: Any = [SimpleNamespace(value=SimpleNamespace(amount=dec("114000")))]
    view = allocation.allocation_view(actor, day, deposits=deposits)
    shares = {c["asset_class"]: c["percent"] for c in view["classes"]}
    assert shares == {
        "equity": "50.00",
        "debt": "16.67",
        "gold": "23.83",
        "deposits": "9.50",
    }
    assert sum(dec(v) for v in shares.values()) == dec("100.00")
    allocation.set_target(
        audit,
        D(2026, 1, 1),
        {"equity": dec("60"), "debt": dec("20"), "gold": dec("15"), "deposits": dec("5")},
    )
    drift = allocation.allocation_view(actor, day, deposits=deposits)["drift"]
    assert {d["asset_class"] for d in drift} == {"equity", "debt", "gold", "deposits"}
