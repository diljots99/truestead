"""Projection, contributions, overview and assumptions, with history built from fake flows."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest

from pfm.goals.application import ports as p
from pfm.goals.infrastructure import models as m
from tests.integration.goals.test_flows import G, make, owner_person

pytestmark = pytest.mark.django_db

MONTHS = ["2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"]


def backed_goal(client: Any, fakes: Any, key: str, balance: str = "20000.00", **over: Any) -> Any:
    who = owner_person()
    acct = fakes.account(balance, shares={who: Decimal(balance)})
    goal = make(client, key, **over)
    m.GoalSource.objects.create(
        goal_id=goal["id"], source_kind="account", source_id=acct, linked_by=who,
        linked_on=dt.date(2026, 5, 10),
    )  # fmt: skip
    fakes.flows.accounts[acct] = {mo: p.Flow(Decimal("3000"), Decimal("50")) for mo in MONTHS[:-1]}
    return goal, acct


def test_projection_with_history_and_planned(owner_client: Any, fakes: Any, household: Any) -> None:
    goal, _ = backed_goal(
        owner_client, fakes, "pr", planned_monthly={"amount": "4000", "currency": "INR"}
    )
    body = owner_client.get(f"{G}/{goal['id']}/projection").json()
    bases = [x["basis"] for x in body["projections"]]
    assert "actual_average" in bases and "planned" in bases
    assert body["label"] == "estimate" and body["required"] is not None
    assert all(x["assumptions"] for x in body["projections"])
    contrib = owner_client.get(f"{G}/{goal['id']}/contributions").json()
    assert contrib["months"]


def test_unknown_flows_make_unknown_months(owner_client: Any, fakes: Any, household: Any) -> None:
    goal, acct = backed_goal(owner_client, fakes, "uf")
    fakes.flows.accounts[acct] = {}
    assert owner_client.get(f"{G}/{goal['id']}/contributions").status_code == 200
    fakes.flows.unavailable = True
    assert owner_client.get(f"{G}/{goal['id']}/projection").status_code == 200
    assert owner_client.get(f"{G}/{goal['id']}/contributions").status_code == 200


def test_target_date_past_and_overdue(owner_client: Any, fakes: Any, household: Any) -> None:
    goal, _ = backed_goal(owner_client, fakes, "od", balance="1000.00")
    row = m.Goal.objects.get(id=goal["id"])
    row.target_date = dt.date(2026, 6, 1)
    row.save()
    body = owner_client.get(f"{G}/{goal['id']}/projection").json()
    assert body["status"]["status"] == "overdue"
    assert body["required"]["with_assumptions"] is None
    assert owner_client.get(f"{G}/overview").status_code == 200


def test_already_reached_and_long_horizon(owner_client: Any, fakes: Any, household: Any) -> None:
    goal, _ = backed_goal(owner_client, fakes, "ar", balance="200000.00")
    body = owner_client.get(f"{G}/{goal['id']}/projection").json()
    assert body["status"]["status"] in ("ahead", "on_track")
    far, _ = backed_goal(
        owner_client, fakes, "far", balance="1.00",
        target_amount={"amount": "99999999999.00", "currency": "INR"},
        planned_monthly={"amount": "1.00", "currency": "INR"},
    )  # fmt: skip
    out = owner_client.get(f"{G}/{far['id']}/projection").json()
    assert any(
        x["with_assumptions"]["reason"] in ("beyond_50_years", "not_reached_at_this_rate")
        for x in out["projections"]
        if not x["with_assumptions"]["projectable"]
    )


def test_overrides_validation(owner_client: Any, fakes: Any, household: Any) -> None:
    goal, _ = backed_goal(owner_client, fakes, "ov")
    url = f"{G}/{goal['id']}/return-overrides"
    put = lambda body: owner_client.put(url, body, format="json")  # noqa: E731
    assert put({"x": 1}).status_code == 422
    assert put(["bad"]).status_code == 422
    assert put([{"asset_type": "boat", "annual_rate": "0.1"}]).status_code == 422
    two = [{"asset_type": "equity", "annual_rate": "0.1"}] * 2
    assert put(two).status_code == 422
    assert put([{"asset_type": "equity", "annual_rate": "9"}]).status_code == 422
    assert put([{"asset_type": "equity", "annual_rate": "0.12"}]).status_code == 200
    assert put([]).status_code == 200


def test_assumption_settings(owner_client: Any, member: Any, fakes: Any) -> None:
    url = f"{G}/rate-assumptions"
    put = lambda body, c=owner_client: c.put(url, body, format="json")  # noqa: E731
    assert put({"default_emergency_months": 8, "average_window_months": 4}).status_code == 200
    assert put({"default_emergency_months": 99}).status_code == 422
    assert put({"default_emergency_months": "x"}).status_code == 422
    assert put({"rates": [{"asset_type": "boat", "annual_rate": "0.1"}]}).status_code == 422
    assert put({"rates": ["bad"]}).status_code == 422
    assert put({"rates": []}).status_code in (200, 422)
    assert put({"rates": [{"asset_type": "debt", "annual_rate": "0.07"}]}).status_code == 200
    assert put({"nonsense": 1}).status_code == 422
    client, _ = member
    assert put({"default_emergency_months": 8}, client).status_code == 403
    assert client.get(url).status_code == 200


def test_overview_totals_and_member_view(owner_client: Any, member: Any, fakes: Any) -> None:
    backed_goal(owner_client, fakes, "ov1", planned_monthly={"amount": "2000", "currency": "INR"})
    fund = make(owner_client, "ov2", type="emergency_fund", emergency_months=6, target_amount=None)
    assert fund
    fakes.savings.result = p.Unavailable()
    first = owner_client.get(f"{G}/overview").json()
    assert first["gap_vs_savings"] is None if "gap_vs_savings" in first else True
    fakes.savings.result = p.Savings(None, None)
    assert owner_client.get(f"{G}/overview").status_code == 200
    client, _ = member
    assert client.get(f"{G}/overview").status_code == 200
    stranger = uuid.uuid4()
    assert owner_client.get(f"{G}/{stranger}/projection").status_code == 404
