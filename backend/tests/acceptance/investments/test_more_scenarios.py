"""Quickstart scenarios 3, 8 and 10 as automated checks (T068, T115, T131)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from pfm.investments.application import (
    corporate_actions,
    discrepancies,
    manual_holdings,
    portfolio,
    ports,
    reallocation,
    reports,
    sips,
)
from pfm.investments.application import transactions as txns
from tests.integration.investments.conftest import *  # noqa: F403

D = dt.date
dec = Decimal
pytestmark = pytest.mark.django_db


def test_scenario_3_stocks_split_dividend_discrepancy_and_backdated_purchase(
    actor, audit, make_instrument, make_holding, buy, sell
):
    fund = make_instrument(kind="stock", identifier_type="nse_symbol", identifier="SAMPLECO")
    holding = make_holding(kind="stock", instrument_id=fund.id, display_name="Sample Co")
    buy(holding, D(2024, 2, 1), "10", "100")
    buy(holding, D(2024, 3, 1), "10", "120")
    sale = sell(holding, D(2024, 4, 1), "15", "150", type="sale")
    position = txns.holding_position(holding)
    assert position.quantity == dec("5")
    assert sale.type == "sale"
    corporate_actions.apply(
        actor,
        audit,
        instrument_id=fund.id,
        kind="split",
        effective_date=D(2024, 5, 1),
        ratio_num=2,
        ratio_den=1,
    )
    after = txns.holding_position(holding)
    assert after.quantity == dec("10") and after.cost == position.cost
    dividend = txns.record(
        actor,
        audit,
        holding,
        txns.TxnInput(
            "dividend_payout",
            D(2024, 6, 1),
            gross_amount=dec("1000"),
            charges=[txns.ChargeInput("tds", dec("100"))],
        ),
    )
    assert dividend.net_amount == dec("900.0000")
    found = discrepancies.open_if_different(audit, holding, D(2024, 6, 2), dec("12"), 3)
    assert found is not None
    assert txns.holding_position(holding).quantity == dec("10")  # not adjusted for you
    buy(holding, D(2024, 1, 1), "5", "90")
    changes = reallocation.proposal(holding)
    assert changes and changes[0].old_gain != changes[0].new_gain
    assert reallocation.apply(audit, holding) is not None
    assert reallocation.proposal(holding) == []


def test_scenario_8_sip_and_unlisted_shares(actor, audit, people, make_holding, buy):
    holding = make_holding()
    for month in (1, 2, 3, 4):
        buy(holding, D(2024, month, 5), "1", "5000", type="sip_instalment")
    plan = sips.detect(audit, holding)
    assert plan is not None
    sips.set_status(audit, plan, "active")
    info = sips.plan_json(plan, D(2024, 6, 20))
    assert info["instalments_made"] == 4 and "2024-05" in info["months_missed"]
    assert info["note"] == ports.NoOpObligations.note  # F10 not present: computed here
    unlisted = manual_holdings.create(
        actor,
        audit,
        kind="unlisted_share",
        name="Own company",
        holders=[(people["owner"], dec(100), None)],
        effective_from=D(2024, 1, 1),
    )
    manual_holdings.owner_valuation(audit, unlisted, D(2024, 6, 1), dec("250000"), "last round")
    shown = portfolio.view_of(unlisted, D(2024, 6, 2))
    assert shown.valuation.status == "Inferred"
    assert shown.valuation.source == "owner estimate"


def test_scenario_10_foreign_holding(actor, audit, make_holding, make_instrument, buy, make_price):
    class Rates:
        def rate_on(self, currency: str, on: dt.date) -> Decimal | None:
            return {D(2024, 1, 1): dec("80"), D(2024, 6, 3): dec("85")}.get(on)

    inst = make_instrument(
        kind="foreign_stock", identifier_type="ticker", identifier="XYZ", currency="USD"
    )
    held = make_holding(
        kind="foreign_stock_etf", instrument_id=inst.id, currency="USD", display_name="US stock"
    )
    buy(held, D(2024, 1, 1), "10", "100")
    make_price(inst, D(2024, 6, 3), "120")
    keep = ports.fx_rates()
    ports.set_fx_rates(Rates())
    try:
        view = portfolio.view_of(held, D(2024, 6, 3))
        assert view.cost_inr == dec("80000.0000") and view.value_inr == dec("102000.0000")
        assert view.value_inr - view.cost_inr == dec("22000.0000")
        later = portfolio.view_of(held, D(2024, 6, 4))  # no rate that day: Unknown, not zero
        assert later.value_inr is None
        statement = reports.foreign_asset_statement(2024)
        assert statement[0]["holding_name"] == "US stock"
        assert statement[0]["acquisition_cost"] is not None
    finally:
        ports.set_fx_rates(keep)


def test_scenario_6_retirement_balances_with_dates_and_no_accrual(actor, audit, make_holding):
    from pfm.investments.application import retirement, stated_values

    epf = make_holding(kind="epf", instrument_id=None, display_name="EPF")
    ppf = make_holding(kind="ppf", instrument_id=None, display_name="PPF")
    retirement.create_account(audit, epf, scheme="epf")
    retirement.create_account(audit, ppf, scheme="ppf", opened_on=D(2020, 4, 1))
    for h, amount in ((epf, "500000"), (ppf, "300000")):
        stated_values.record(audit, h, D(2026, 3, 31), dec(amount), "statement")
    txns.record(
        actor,
        audit,
        epf,
        txns.TxnInput("contribution_employee", D(2026, 8, 1), gross_amount=dec("4000")),
    )
    txns.record(
        actor,
        audit,
        epf,
        txns.TxnInput("contribution_employer", D(2026, 8, 1), gross_amount=dec("3000")),
    )
    summary = retirement.summary(actor, D(2026, 12, 31))
    by_name = {a["display_name"]: a for a in summary["accounts"]}
    assert by_name["EPF"]["balance"] is not None
    assert by_name["EPF"]["as_of"] == "2026-03-31"  # last confirmed nine months ago, shown
    assert by_name["EPF"]["employee_this_fy"] == "4000.0000"
    assert by_name["EPF"]["employer_this_fy"] == "3000.0000"
    assert "never added" in by_name["PPF"]["projection_label"]
    assert by_name["PPF"]["maturity_or_vesting_date"] is not None
    assert summary["total"] == f"{sum(dec(a['balance']) for a in summary['accounts']):f}"
