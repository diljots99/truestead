"""Behaviour tests for portfolio, returns, allocation, SIP, stated-value and report services."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from pfm.investments.application import (
    allocation,
    corporate_actions,
    discrepancies,
    portfolio,
    reallocation,
    reports,
    retirement,
    returns,
    sips,
    stated_values,
)
from pfm.investments.application import transactions as txns
from pfm.investments.infrastructure.models import InvestmentTransaction

D = dt.date
dec = Decimal
pytestmark = pytest.mark.django_db


def test_view_values_a_holding_from_a_published_price(make_holding, buy, make_price, fund):
    holding = make_holding()
    buy(holding, D(2024, 1, 1), "100", "10")
    make_price(fund, D(2024, 6, 3), "12.5")
    view = portfolio.view_of(holding, D(2024, 6, 3))
    assert view.valuation.amount == dec("1250.00")
    data = portfolio.holding_json(view, D(2024, 6, 3))
    assert data["id"] == str(holding.id)


def test_portfolio_summary_lists_unvalued_holdings(actor, make_holding, buy, make_price, fund):
    valued = make_holding(display_name="Valued")
    buy(valued, D(2024, 1, 1), "10", "10")
    make_price(fund, D(2024, 6, 3), "11")
    summary = portfolio.portfolio_summary(actor, D(2024, 6, 3))
    assert summary["unvalued_count"] + summary["valued_count"] == 1


def test_returns_for_a_holding_use_xirr(actor, make_holding, buy, make_price, fund):
    holding = make_holding()
    buy(holding, D(2023, 6, 1), "100", "10")
    make_price(fund, D(2024, 6, 1), "12")
    result = returns.for_scope(actor, "holding", str(holding.id), "all", D(2024, 6, 1))
    assert result["excluded"] == []
    assert abs(Decimal(result["xirr"]) - dec("20")) < dec("0.5")


def test_returns_exclude_a_holding_with_no_value(actor, make_holding, buy):
    holding = make_holding()
    buy(holding, D(2023, 6, 1), "100", "10")
    result = returns.for_scope(actor, "portfolio", None, "all", D(2024, 6, 1))
    assert result["excluded"]


def test_allocation_and_targets(actor, audit, make_holding, buy, make_price, fund):
    holding = make_holding()
    buy(holding, D(2024, 1, 1), "10", "10")
    make_price(fund, D(2024, 6, 3), "10")
    allocation.set_target(audit, D(2024, 1, 1), {"equity": dec("60"), "debt": dec("40")})
    view = allocation.allocation_view(actor, D(2024, 6, 3))
    assert view["classes"]


def test_stated_value_needs_a_basis_for_an_estimate(audit, make_holding):
    holding = make_holding()
    with pytest.raises(Exception):  # noqa: B017
        stated_values.record(audit, holding, D(2024, 1, 1), dec("100"), "owner_estimate")
    row = stated_values.record(audit, holding, D(2024, 1, 1), dec("100"), "statement")
    assert row.amount == dec("100")


def test_sip_plan_lifecycle(audit, make_holding, buy):
    holding = make_holding()
    for month in (1, 2, 3):
        buy(holding, D(2024, month, 5), "1", "1000", type="sip_instalment")
    plan = sips.create(audit, holding, dec("1000"), 5, D(2024, 1, 5))
    paused = sips.set_status(audit, plan, "paused", D(2024, 4, 1))
    assert paused.status == "paused"
    assert sips.plan_json(paused, D(2024, 4, 2))["status"] == "paused"


def test_discrepancy_opens_only_when_different(audit, make_holding, buy):
    holding = make_holding()
    buy(holding, D(2024, 1, 1), "10", "10")
    assert discrepancies.open_if_different(audit, holding, D(2024, 2, 1), dec("10"), 3) is None
    row = discrepancies.open_if_different(audit, holding, D(2024, 2, 1), dec("12"), 3)
    assert row is not None
    assert not discrepancies.matches_statement(holding)
    discrepancies.resolve(audit, row, "dismissed_with_reason", "registrar rounding")
    assert discrepancies.matches_statement(holding)


def test_split_changes_units_not_cost(actor, audit, make_holding, buy, fund):
    holding = make_holding()
    buy(holding, D(2024, 1, 1), "10", "100")
    corporate_actions.apply(
        actor,
        audit,
        instrument_id=fund.id,
        kind="split",
        effective_date=D(2024, 3, 1),
        ratio_num=2,
        ratio_den=1,
    )
    position = txns.holding_position(holding)
    assert position.quantity == dec("20")
    assert position.cost == dec("1000.0000")


def test_backdated_purchase_proposes_a_reallocation(actor, audit, make_holding, buy, sell):
    holding = make_holding()
    buy(holding, D(2024, 1, 1), "10", "100")
    sell(holding, D(2024, 3, 1), "5", "150")
    buy(holding, D(2023, 6, 1), "10", "50")  # back-dated: FIFO now takes the cheaper lot
    changes = reallocation.proposal(holding)
    assert len(changes) == 1
    assert changes[0].new_cost < changes[0].old_cost
    batch = reallocation.apply(audit, holding)
    assert batch is not None
    assert reallocation.proposal(holding) == []


def test_realised_gains_report(actor, make_holding, buy, sell):
    holding = make_holding()
    buy(holding, D(2024, 1, 1), "10", "100")
    sell(holding, D(2024, 6, 1), "10", "120")
    rows: list[dict[str, Any]] = reports.realised_gains(2024)
    assert rows
    assert InvestmentTransaction.objects.filter(holding=holding).count() == 2


def test_retirement_account_and_summary(actor, audit, make_holding):
    holding = make_holding(kind="ppf", instrument_id=None, display_name="PPF")
    account = retirement.create_account(audit, holding, scheme="ppf", opened_on=D(2015, 4, 1))
    assert account.maturity_or_vesting_date == D(2031, 3, 31)
    retirement.confirm_balance(audit, account, D(2024, 3, 31), dec("500000"))
    summary = retirement.summary(actor, D(2024, 4, 1))
    assert summary
