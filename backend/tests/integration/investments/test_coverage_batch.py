"""Corporate actions, SIP lifecycle, returns windows, switches and allocation edge paths."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest

from pfm.investments.application import (
    allocation,
    corporate_actions,
    errors,
    portfolio,
    returns,
    sips,
)
from pfm.investments.application import transactions as txns
from pfm.investments.domain import returns as rets
from pfm.investments.domain.cashflows import CashFlow

D = dt.date
dec = Decimal
pytestmark = pytest.mark.django_db


def act(actor: Any, audit: Any, fund: Any, **kw: Any) -> Any:
    base: dict[str, Any] = {
        "instrument_id": fund.id,
        "effective_date": D(2024, 3, 1),
        "ratio_num": 1,
        "ratio_den": 1,
    }
    return corporate_actions.apply(actor, audit, **{**base, **kw})


def test_corporate_action_validation(actor, audit, fund):
    with pytest.raises(errors.InvalidTransaction):
        act(actor, audit, fund, kind="nonsense")
    with pytest.raises(errors.InvalidTransaction):
        act(actor, audit, fund, kind="split", ratio_num=0)
    with pytest.raises(errors.InvalidTransaction):
        act(actor, audit, fund, kind="split", instrument_id=uuid.uuid4())
    with pytest.raises(errors.InvalidTransaction):
        act(actor, audit, fund, kind="merger")


def test_bonus_rights_name_change_and_merger(
    actor, audit, fund, make_holding, buy, make_instrument
):
    holding = make_holding()
    buy(holding, D(2024, 1, 1), "10", "100")
    act(actor, audit, fund, kind="bonus", ratio_num=1, ratio_den=2)
    assert txns.holding_position(holding).quantity == dec("15")
    with pytest.raises(errors.InvalidTransaction):
        act(actor, audit, fund, kind="rights", ratio_num=1, ratio_den=5)
    act(actor, audit, fund, kind="rights", ratio_num=1, ratio_den=5, rights_price=dec("90"))
    assert txns.holding_position(holding).quantity == dec("18")
    other = make_instrument()
    act(actor, audit, fund, kind="name_change", new_instrument_id=other.id)
    act(actor, audit, fund, kind="merger", ratio_num=2, ratio_den=1, new_instrument_id=other.id)
    assert txns.holding_position(holding).quantity == dec("36")


def test_sip_detection_and_lifecycle(actor, audit, make_holding, buy):
    holding = make_holding()
    for month in (1, 2, 3, 4):
        buy(holding, D(2024, month, 5), "1", "1000", type="sip_instalment")
    plan = sips.detect(audit, holding)
    assert plan is not None and plan.status == "detected"
    assert sips.detect(audit, holding) is None  # one open plan per holding
    active = sips.set_status(audit, plan, "active")
    assert sips.set_status(audit, active, "ended", D(2024, 6, 1)).end_date == D(2024, 6, 1)
    with pytest.raises(errors.InvalidHolding):
        sips.set_status(audit, active, "active")
    with pytest.raises(errors.InvalidHolding):
        sips.create(audit, holding, dec("0"), 5, D(2024, 1, 1))
    with pytest.raises(Exception):  # noqa: B017
        sips.get_plan(uuid.uuid4())
    made = sips.create(audit, holding, dec("1000"), 5, D(2024, 1, 5))
    assert sips.plan_json(made, D(2024, 5, 20))["amount"]


def test_returns_windows_and_errors(actor, make_holding, buy, make_price, fund):
    holding = make_holding()
    buy(holding, D(2022, 1, 3), "10", "100")
    make_price(fund, D(2023, 11, 30), "110")
    make_price(fund, D(2024, 11, 29), "130")
    as_of = D(2024, 11, 30)
    for period in ("all", "fy", "1y", "3y"):
        out = returns.for_scope(actor, "portfolio", None, period, as_of)
        assert out["period"] == period
    custom = returns.for_scope(
        actor, "class", "equity", "custom", as_of, start=D(2023, 12, 1), end=D(2024, 11, 29)
    )
    assert custom["basis"] == "inr"
    native = returns.for_scope(actor, "holding", str(holding.id), "all", as_of, basis="native")
    assert native["basis"] == "native"
    for bad in (
        lambda: returns.for_scope(actor, "portfolio", None, "7y", as_of),
        lambda: returns.for_scope(actor, "portfolio", None, "custom", as_of),
        lambda: returns.for_scope(actor, "portfolio", None, "all", as_of, basis="usd"),
        lambda: returns.for_scope(actor, "galaxy", None, "all", as_of),
    ):
        with pytest.raises(returns.ReturnsError):
            bad()
    with pytest.raises(errors.UnknownHolding):
        returns.for_scope(actor, "holding", str(uuid.uuid4()), "all", as_of)
    assert returns.uuid_or_none(None) is None
    assert returns.financial_year_start(D(2025, 1, 5)) == D(2024, 4, 1)
    assert returns.window_for("1y", D(2024, 2, 29), None, None).start == D(2023, 2, 28)


def test_xirr_edge_paths():
    flows = [CashFlow(D(2024, 1, 1), dec("-100")), CashFlow(D(2024, 1, 2), dec("1000000"))]
    assert rets.xirr(flows).rate is None  # an absurd rate is shown as Unknown, never a number
    assert rets.xirr(
        [CashFlow(D(2024, 1, 1), dec("-100")), CashFlow(D(2024, 12, 31), dec("0.01"))]
    ).rate
    assert rets.period_flows([], D(2024, 1, 1), D(2024, 2, 1), None, dec("1")) is None
    out = rets.period_flows(
        [CashFlow(D(2024, 1, 15), dec("-5"))], D(2024, 1, 1), D(2024, 2, 1), dec("10"), dec("20")
    )
    assert out is not None and len(out) == 3
    assert rets.cagr(dec("1"), dec("2"), D(2024, 1, 2), D(2024, 1, 1)).rate is None


def test_switch_moves_value_without_cash(actor, audit, make_holding, make_instrument, buy):
    source = make_holding()
    target = make_holding(display_name="Target", instrument_id=make_instrument().id)
    buy(source, D(2024, 1, 1), "10", "100")
    out, into = txns.record_switch(
        actor, audit, source, target, D(2024, 2, 1), dec("4"), dec("500"), dec("5")
    )
    assert txns.holding_position(source).quantity == dec("6")
    assert txns.holding_position(target).quantity == dec("5")
    assert out.cash_leg_status == "not_applicable" and into.type == "switch_in"


def test_allocation_split_and_target_errors(actor, audit, make_holding, buy, make_price, fund):
    holding = make_holding()
    buy(holding, D(2024, 1, 1), "10", "100")
    make_price(fund, D(2024, 6, 3), "100")
    allocation.set_split(audit, holding, D(2024, 1, 1), {"equity": dec("65"), "debt": dec("35")})
    with pytest.raises(errors.InvalidHolding):
        allocation.set_split(
            audit, holding, D(2024, 1, 1), {"equity": dec("65"), "debt": dec("35")}
        )
    with pytest.raises(errors.InvalidHolding):
        allocation.set_split(audit, holding, D(2024, 2, 1), {"equity": dec("10")})
    with pytest.raises(errors.InvalidHolding):
        allocation.allocation_view(actor, D(2024, 6, 3), view="nope")
    allocation.set_target(audit, D(2024, 1, 1), {"equity": dec("60"), "debt": dec("40")})
    view = allocation.allocation_view(actor, D(2024, 6, 3))
    assert view["classes"]
    legal = allocation.allocation_view(actor, D(2024, 6, 3), view="legal")
    assert legal["classes"]


def test_portfolio_views_for_closed_and_foreign_holdings(actor, audit, make_holding, buy):
    from pfm.investments.application import holdings

    holding = make_holding()
    buy(holding, D(2024, 1, 1), "10", "100")
    assert portfolio.lots_json(holding, D(2024, 2, 1))
    assert portfolio.my_share(holding, actor.person_id, "responsibility", D(2024, 2, 1)) == dec(100)
    flagged = holdings.set_foreign_flag(audit, holding, True)
    assert flagged.foreign_asset
    day = D(2024, 2, 1)
    assert portfolio.holding_json(portfolio.view_of(flagged, day), day)["foreign_asset"]
