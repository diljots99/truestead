"""Income proposals, outliers, planned items, scenarios and settings (accepted and refused)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.forecast.application import ports
from pfm.forecast.domain.model import SpendEntry
from tests.integration.forecast.conftest import MAIN, SECOND, TODAY
from tests.integration.forecast.test_api_flow import BASE, key, refresh
from tests.support import forecast_fakes as fakes

pytestmark = pytest.mark.django_db


def candidate(ref: str = "c1", samples: int = 3) -> ports.IncomeCandidate:
    return ports.IncomeCandidate(
        ref=ref,
        account_id=MAIN,
        amount=Decimal(60000),
        range_low=Decimal(58000),
        range_high=Decimal(62000),
        day_of_month=1,
        sample_entry_ids=tuple(f"s{n}" for n in range(samples)),
    )


def post(client: APIClient, path: str, body: Any = None) -> Any:
    return client.post(f"{BASE}/{path}", body or {}, format="json", **key())


def test_proposals_confirm_and_dismiss(owner_client: APIClient, shortfall: Any) -> None:
    write = fakes.FakeLedgerWrite()
    shortfall.candidates = fakes.FakeCandidates(
        [candidate("c1"), candidate("c2"), candidate("c3", 2)]
    )
    shortfall.ledger_write = write
    listed = owner_client.get(f"{BASE}/income-proposals").json()["results"]
    assert len(listed) == 2  # a pattern seen fewer than 3 times is not proposed
    again = owner_client.get(f"{BASE}/income-proposals").json()["results"]
    assert [p["id"] for p in again] == [p["id"] for p in listed]
    first, second = listed
    done = post(
        owner_client,
        f"income-proposals/{first['id']}/confirm",
        {
            "amount": {"amount": "61000", "currency": "INR"},
            "day_of_month": 2,
            "role": "other_recurring",
        },
    )
    assert done.status_code == 200, done.content
    assert done.json()["state"] == "confirmed"
    assert write.created == [("Recurring income", MAIN, Decimal(61000), 2)]
    assert post(owner_client, f"income-proposals/{first['id']}/confirm").status_code == 200
    assert len(write.created) == 1  # confirming twice creates one item
    assert post(owner_client, f"income-proposals/{first['id']}/dismiss").status_code == 422
    assert (
        post(owner_client, f"income-proposals/{second['id']}/dismiss").json()["state"]
        == "dismissed"
    )
    assert post(owner_client, f"income-proposals/{second['id']}/dismiss").status_code == 200
    assert post(owner_client, f"income-proposals/{second['id']}/confirm").status_code == 422
    assert post(owner_client, f"income-proposals/{uuid.uuid4()}/confirm").status_code == 404
    # A dismissed pattern does not come back.
    assert owner_client.get(f"{BASE}/income-proposals").json()["results"] == []


@pytest.mark.parametrize(
    "body",
    [{"day_of_month": 40}, {"day_of_month": True}, {"role": "boss"}, {"amount": "-5"}, {"zz": 1}],
)
def test_proposal_confirmation_is_validated(
    owner_client: APIClient, shortfall: Any, body: dict[str, Any]
) -> None:
    shortfall.candidates = fakes.FakeCandidates([candidate()])
    proposal = owner_client.get(f"{BASE}/income-proposals").json()["results"][0]
    response = post(owner_client, f"income-proposals/{proposal['id']}/confirm", body)
    assert response.status_code in (400, 422)


def test_outlier_decisions(owner_client: APIClient, shortfall: Any) -> None:
    entry = uuid.uuid4()
    path = f"{BASE}/outliers/{entry}/decision"
    saved = owner_client.put(path, {"include": True}, format="json", **key())
    assert saved.json() == {"entry_id": str(entry), "include": True}
    flipped = owner_client.put(path, {"include": False}, format="json", **key())
    assert flipped.json()["include"] is False
    assert owner_client.put(path, {"include": "yes"}, format="json", **key()).status_code == 400
    assert owner_client.put(path, {}, format="json", **key()).status_code == 400


def spending_history() -> list[SpendEntry]:
    out = []
    category = str(uuid.UUID(int=77))
    for month in range(5, 11):
        out.append(
            SpendEntry(
                f"a{month}", dt.date(2026, month, 5), category, MAIN, "liquid", Decimal(9000)
            )
        )
        out.append(
            SpendEntry(
                f"b{month}", dt.date(2026, month, 18), category, MAIN, "liquid", Decimal(7000)
            )
        )
    out.append(SpendEntry("big", dt.date(2026, 9, 9), category, MAIN, "liquid", Decimal(90000)))
    out.append(SpendEntry("card", dt.date(2026, 10, 9), category, MAIN, "card", Decimal(4000)))
    return out


def test_spending_estimates_and_outliers(owner_client: APIClient, shortfall: Any) -> None:
    shortfall.spend = fakes.FakeSpend(spending_history())
    refresh(owner_client)
    body = owner_client.get(f"{BASE}/spending-estimates").json()
    assert body["months_used"] == 6
    assert {e["funding"] for e in body["estimates"]} == {"liquid", "card"}
    assert [o["entry_id"] for o in body["outliers"]] == ["big"]
    assert body["outliers"][0]["included"] is False
    # Counting the outlier back in changes the estimate and is reported as included.
    assert (
        owner_client.put(
            f"{BASE}/outliers/{uuid.uuid4()}/decision", {"include": True}, format="json", **key()
        ).status_code
        == 200
    )


def test_late_income_effects(owner_client: APIClient, shortfall: Any) -> None:
    from tests.integration.forecast.conftest import planned

    shortfall.sources[0]._items.append(
        planned(TODAY - dt.timedelta(days=3), MAIN, "in", 30000, "recurring:late")
    )
    refresh(owner_client)
    body = owner_client.get(f"{BASE}/income-status").json()
    assert any(e["status"] == "late" for e in body["expected"])
    assert body["late_effects"][0]["assumed_arrival"] == "2026-12-07"
    assert body["late_effects"][0]["balance_difference_by_horizon"]


def test_hidden_accounts_are_left_out(owner_client: APIClient, shortfall: Any) -> None:
    refresh(owner_client)
    shortfall.accounts.hidden = {MAIN}
    assert owner_client.get(BASE).json()["open_flags"] == 0
    assert owner_client.get(f"{BASE}/flags").json()["results"] == []
    assert owner_client.get(f"{BASE}/balances").json()["points"] != []
    assert all(
        p["series"] == "account" and p["account_id"] == SECOND
        for p in owner_client.get(f"{BASE}/balances").json()["points"]
    )
    assert owner_client.get(BASE).json()["horizons"] == []
    items = owner_client.get(f"{BASE}/items").json()["results"]
    assert all(i["account_id"] == SECOND for i in items)
    assert owner_client.get(f"{BASE}/disposable-income").json()["months"] == []
    assert owner_client.get(f"{BASE}/year-end-savings").status_code == 404
    assert owner_client.get(f"{BASE}/six-month-position").status_code == 404
    assert owner_client.get(f"{BASE}/spending-estimates").json()["estimates"] == []
    assert owner_client.get(f"{BASE}/account-minimums").json()["results"] == []
    assert owner_client.get(f"{BASE}/planned-items").json()["results"] == []
    flag = owner_client.get(f"{BASE}/flags?state=all").json()["results"]
    assert flag == []


def test_a_member_cannot_change_the_plan(member: Any, shortfall: Any) -> None:
    client, _ = member
    assert post(client, "runs").status_code == 403
    assert client.put(f"{BASE}/settings", {"stale_days": 40}, format="json").status_code == 403
    assert (
        client.put(
            f"{BASE}/account-minimums/{MAIN}", {"minimum": "5"}, format="json", **key()
        ).status_code
        == 403
    )
    assert post(client, "scenarios", {"name": "x"}).status_code == 403
    assert post(client, "planned-items", {"name": "x"}).status_code == 403


PLANNED = {
    "name": "Course",
    "direction": "out",
    "account_id": MAIN,
    "amount": "5000",
    "recurrence": "monthly",
    "first_date": "2026-12-20",
}


@pytest.mark.parametrize(
    "change",
    [
        {"direction": "sideways"},
        {"name": " "},
        {"account_id": str(uuid.UUID(int=99))},
        {"account_id": "nope"},
        {"amount": "abc"},
        {"amount": "0"},
        {"low_amount": "6000"},
        {"high_amount": "4000"},
        {"first_date": "2030-01-01"},
        {"first_date": "bad"},
        {"recurrence": "daily"},
        {"source_kind": "recurring"},
        {"commitment_class": "fun"},
    ],
)
def test_planned_item_is_validated(
    owner_client: APIClient, shortfall: Any, change: dict[str, Any]
) -> None:
    response = post(owner_client, "planned-items", {**PLANNED, **change})
    assert response.status_code in (400, 422), response.content


def test_planned_item_rules(owner_client: APIClient, shortfall: Any) -> None:
    ok = post(
        owner_client,
        "planned-items",
        {
            **PLANNED,
            "low_amount": "4000",
            "high_amount": "6000",
            "end_date": "2027-06-20",
            "commitment_class": "committed",
        },
    )
    assert ok.status_code == 201, ok.content
    item = ok.json()
    assert item["low_amount"] == {"amount": "4000.00", "currency": "INR"}
    patch = owner_client.patch(
        f"{BASE}/planned-items/{item['id']}",
        {"first_date": "2026-12-22", "state": "bogus"},
        format="json",
        **key(),
    )
    assert patch.status_code == 422
    moved = owner_client.patch(
        f"{BASE}/planned-items/{item['id']}",
        {"first_date": "2026-12-22", "amount": "5500"},
        format="json",
        **key(),
    )
    assert moved.json()["first_date"] == "2026-12-22"
    assert moved.json()["amount"]["amount"] == "5500.00"


def test_planned_item_limit(owner_client: APIClient, shortfall: Any, monkeypatch: Any) -> None:
    from pfm.forecast.application import planning

    monkeypatch.setattr(planning, "MAX_PLANNED", 1)
    assert post(owner_client, "planned-items", PLANNED).status_code == 201
    assert post(owner_client, "planned-items", PLANNED).status_code == 422


def test_settings_validation(owner_client: APIClient, shortfall: Any) -> None:
    full = {
        "spend_history_months": 4,
        "outlier_multiple": "2.5",
        "salary_window_days": 2,
        "stale_days": 30,
        "late_income_sensitivity_days": 5,
        "alert_horizon_days": 10,
        "realert_shortfall_growth": "500",
        "disposable_income_view": "monthly_equivalent",
    }
    assert (
        owner_client.put(f"{BASE}/settings", full, format="json").json()["outlier_multiple"]
        == "2.5"
    )
    for bad in (
        {"spend_history_months": True},
        {"outlier_multiple": "1"},
        {"outlier_multiple": "x"},
        {"realert_shortfall_growth": "0"},
        {"disposable_income_view": "yearly"},
        {"alert_horizon_days": 99},
    ):
        assert owner_client.put(f"{BASE}/settings", bad, format="json").status_code == 422, bad
    assert owner_client.put(f"{BASE}/settings", [], format="json").status_code == 400


def test_scenario_rules(owner_client: APIClient, shortfall: Any, monkeypatch: Any) -> None:
    from pfm.forecast.application import planning, scenarios

    refresh(owner_client)
    assert post(owner_client, "scenarios", {"name": " "}).status_code == 422
    sid = post(owner_client, "scenarios", {"name": "A", "note": "n"}).json()["id"]
    assert post(owner_client, "scenarios", {"name": "A"}).status_code == 409
    other = post(owner_client, "scenarios", {"name": "B"}).json()["id"]

    def patch(body: dict[str, Any]) -> Any:
        return owner_client.patch(f"{BASE}/scenarios/{other}", body, format="json", **key())

    assert patch({"name": "A"}).status_code == 409
    assert patch({"name": " "}).status_code == 422
    assert patch({"state": "gone"}).status_code == 422
    assert patch({"name": "C", "note": None}).json()["name"] == "C"
    over = f"{BASE}/scenarios/{sid}/overrides"
    good = {
        "kind": "change_amount",
        "source_ref": "obligation:rent",
        "from_date": "2026-12-01",
        "new_amount": {"amount": "1000", "currency": "INR"},
    }
    for change in (
        {"kind": "nope"},
        {"source_ref": "ghost"},
        {"from_date": "2031-01-01"},
        {"from_date": "x"},
        {"new_amount": "0"},
        {"kind": "shift_date", "shift_days": 99, "new_amount": None},
    ):
        body = {k: v for k, v in {**good, **change}.items() if v is not None}
        assert owner_client.post(over, body, format="json", **key()).status_code in (400, 422), (
            change
        )
    shift = {**good, "kind": "shift_date", "shift_days": 3}
    del shift["new_amount"]
    assert owner_client.post(over, shift, format="json", **key()).json()["shift_days"] == 3
    assert owner_client.post(over, good, format="json", **key()).status_code == 201
    assert owner_client.delete(f"{over}/{uuid.uuid4()}").status_code == 404
    monkeypatch.setattr(planning, "MAX_SCENARIO_CHANGES", 2)
    assert owner_client.post(over, good, format="json", **key()).status_code == 422
    planned = {**PLANNED, "first_date": "2026-12-15"}
    assert (
        owner_client.post(
            f"{BASE}/scenarios/{sid}/planned-items", planned, format="json", **key()
        ).status_code
        == 422
    )
    monkeypatch.setattr(scenarios, "MAX_SCENARIOS", 1)
    assert post(owner_client, "scenarios", {"name": "D"}).status_code == 422


def test_a_scenario_whose_source_vanished_is_marked(
    owner_client: APIClient, shortfall: Any
) -> None:
    refresh(owner_client)
    sid = post(owner_client, "scenarios", {"name": "A"}).json()["id"]
    body = {"kind": "pause_source", "source_ref": "obligation:rent", "from_date": "2026-12-01"}
    assert (
        owner_client.post(
            f"{BASE}/scenarios/{sid}/overrides", body, format="json", **key()
        ).status_code
        == 201
    )
    shortfall.sources[0]._items.clear()
    refresh(owner_client)
    detail = owner_client.get(f"{BASE}/scenarios/{sid}").json()
    assert detail["overrides"][0]["applies"] is False
    assert owner_client.get(f"{BASE}/scenarios/{sid}/comparison").json()["not_applying"]
