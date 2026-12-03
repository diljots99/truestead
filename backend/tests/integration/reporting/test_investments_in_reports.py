# ruff: noqa: F811
"""Investment holdings through the investments adapters: valuation, classes and holder shares."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal as D
from typing import Any

import pytest

from pfm.reporting.application import positions, reports
from pfm.reporting.domain.model import ReportParams, ReportType, Scope, View
from pfm.reporting.domain.periods import resolve
from tests.integration.investments.conftest import (  # noqa: F401
    audit,
    buy,
    fund,
    make_holding,
    make_instrument,
    make_price,
    people,
)

pytestmark = pytest.mark.django_db
NOV = resolve("month", dt.date(2026, 11, 1))


def test_a_held_fund_is_valued_at_its_published_price_and_reaches_member_views(
    actor: Any, people: dict[str, Any], make_holding: Any, buy: Any, make_price: Any, fund: Any
) -> None:
    holding = make_holding(
        shares=[(people["owner"], D(60), None), (people["spouse"], D(40), None)],
        effective_from=dt.date(2026, 1, 1),
    )
    buy(holding, dt.date(2026, 11, 2), "100", "10")
    make_price(fund, dt.date(2026, 11, 30), "12")
    household = reports.run(actor, ReportParams(ReportType.BALANCE_SHEET, NOV, view=View.LEGAL))
    sheet = household.statements[0]
    holdings = [ln for s in sheet.sections for ln in s.lines if ln.label == "Sample Fund folio"]
    assert holdings and holdings[0].values[0] == D("1200.00")
    mine = reports.run(
        actor,
        ReportParams(
            ReportType.BALANCE_SHEET, NOV, view=View.LEGAL, scope=Scope("member", people["owner"])
        ),
    )
    share = [
        ln for s in mine.statements[0].sections for ln in s.lines if ln.label == "Sample Fund folio"
    ]
    assert share[0].values[0] == D("720.00")  # 60% of 1,200.00
    worth = positions.for_actor(actor).net_worth(dt.date(2026, 11, 30), view=View.LEGAL)
    # the dashboard figure and the statement agree (the unmatched cash leg is a negative asset)
    assert (worth.assets,) == sheet.totals["assets"]
    savings = positions.for_actor(actor).net_savings(dt.date(2026, 11, 1), dt.date(2026, 11, 30))
    assert savings.net_savings == savings.income - savings.expenses


def test_closed_and_unknown_holdings_are_left_out_of_valuations(
    actor: Any, people: dict[str, Any], make_holding: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pfm.investments.application import public
    from pfm.reporting.infrastructure.facts import build_facts

    holding = make_holding(effective_from=dt.date(2026, 1, 1))
    ids = {h["id"]: h["ledger_account_id"] for h in public.report_holdings()}
    summary = {
        "holdings": [
            {"id": str(holding.id), "state": "closed"},
            {"id": str(uuid.uuid4()), "state": "active"},
        ]
    }
    monkeypatch.setattr(public, "holding_valuations", lambda *a, **k: summary)
    facts = build_facts(actor)
    assert facts.valuations.market_values(dt.date(2026, 11, 30)) == {}
    assert (
        facts.shares.change_dates(ids[holding.id], dt.date(2026, 1, 1), dt.date(2026, 12, 31)) == []
    )
