"""The forecast API end to end on the real database (US1-US3, T043-T062)."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.common.tenancy import activate_tenant
from pfm.forecast.application import runs
from tests.integration.forecast.conftest import MAIN, SECOND

pytestmark = pytest.mark.django_db
BASE = "/api/v1/forecast"


def key() -> dict[str, str]:
    return {"HTTP_IDEMPOTENCY_KEY": str(uuid.uuid4())}


def refresh(client: APIClient) -> Any:
    response = client.post(f"{BASE}/runs", {}, format="json", **key())
    assert response.status_code == 202, response.content
    return response.json()


def test_nothing_before_the_first_run(owner_client: APIClient, shortfall: Any) -> None:
    response = owner_client.get(BASE)
    assert response.status_code == 404
    assert response.json()["code"] == "no_forecast_yet"


def test_refresh_then_overview(owner_client: APIClient, shortfall: Any) -> None:
    run = refresh(owner_client)
    assert run["role"] == "current"
    body = owner_client.get(BASE).json()
    assert body["label"] == "projection"
    assert body["status"] == "current"
    assert body["run_id"] == run["id"]
    assert {h["key"] for h in body["horizons"]} == {"d30", "d60", "d90", "m6", "m12"}
    assert body["open_flags"] == 1
    assert body["flags"][0]["kind"] == "negative"
    assert body["flags"][0]["account_id"] == MAIN


def test_two_refreshes_keep_one_current(owner_client: APIClient, shortfall: Any) -> None:
    first = refresh(owner_client)
    second = refresh(owner_client)
    listing = owner_client.get(f"{BASE}/runs").json()["results"]
    assert [r["role"] for r in listing].count("current") == 1
    assert first["id"] != second["id"]
    detail = owner_client.get(f"{BASE}/runs/{second['id']}").json()
    assert detail["replays"] is True


def test_refresh_is_rate_limited(owner_client: APIClient, shortfall: Any) -> None:
    for _ in range(6):
        refresh(owner_client)
    response = owner_client.post(f"{BASE}/runs", {}, format="json", **key())
    assert response.status_code == 429


def test_refresh_needs_an_idempotency_key(owner_client: APIClient, shortfall: Any) -> None:
    assert owner_client.post(f"{BASE}/runs", {}, format="json").status_code == 400


def test_reads(owner_client: APIClient, shortfall: Any) -> None:
    refresh(owner_client)
    assumptions = owner_client.get(f"{BASE}/assumptions").json()
    assert assumptions["assumptions"]
    balances = owner_client.get(f"{BASE}/balances?granularity=month_end").json()
    assert {p["granularity"] for p in balances["points"]} == {"month_end"}
    legal = owner_client.get(f"{BASE}/balances?basis=legal").json()
    assert any(p["series"] == "total_legal" for p in legal["points"])
    assert owner_client.get(f"{BASE}/balances?basis=nope").status_code == 400
    assert owner_client.get(f"{BASE}/balances?granularity=week").status_code == 400
    items = owner_client.get(f"{BASE}/items?account_id={MAIN}&source_kind=obligation").json()
    assert [i["name"] for i in items["results"]] == ["obligation:rent"]
    assert owner_client.get(f"{BASE}/items?from=bad").status_code == 400
    assert owner_client.get(f"{BASE}/items?limit=x").status_code == 400
    dated = owner_client.get(f"{BASE}/items?from=2026-12-11&to=2026-12-31").json()
    assert all(i["date"] >= "2026-12-11" for i in dated["results"])
    for path in ("disposable-income", "year-end-savings", "six-month-position", "income-status"):
        body = owner_client.get(f"{BASE}/{path}").json()
        assert body["label"] == "projection", path
    assert owner_client.get(f"{BASE}/disposable-income?view=x").status_code == 400
    view = owner_client.get(f"{BASE}/disposable-income?view=monthly_equivalent").json()
    assert view["view"] == "monthly_equivalent"
    spending = owner_client.get(f"{BASE}/spending-estimates").json()
    assert "estimates" in spending


def test_flag_lifecycle(owner_client: APIClient, shortfall: Any) -> None:
    refresh(owner_client)
    flags = owner_client.get(f"{BASE}/flags").json()["results"]
    assert len(flags) == 1
    flag = flags[0]
    assert flag["suggestion"]["label"] == "guidance"
    assert owner_client.get(f"{BASE}/flags/{flag['id']}").json()["id"] == flag["id"]
    assert owner_client.get(f"{BASE}/flags?state=weird").status_code == 400
    # Fixing the shortfall clears the flag on the next run.
    owner_client.put(
        f"{BASE}/account-minimums/{MAIN}",
        {"minimum": {"amount": "0", "currency": "INR"}},
        format="json",
        **key(),
    )
    shortfall.sources[0]._items.clear()
    refresh(owner_client)
    assert owner_client.get(f"{BASE}/flags").json()["results"] == []
    cleared = owner_client.get(f"{BASE}/flags?state=cleared").json()["results"]
    assert [f["state"] for f in cleared] == ["cleared"]
    assert len(owner_client.get(f"{BASE}/flags?state=all").json()["results"]) == 1
    assert owner_client.get(f"{BASE}/flags/{uuid.uuid4()}").status_code == 404
    assert owner_client.get(f"{BASE}/flags/not-an-id").status_code == 400


def test_minimums_and_planned_items(owner_client: APIClient, shortfall: Any) -> None:
    response = owner_client.put(
        f"{BASE}/account-minimums/{MAIN}",
        {"minimum": {"amount": "10000", "currency": "INR"}, "effective_from": "2026-12-01"},
        format="json",
        **key(),
    )
    assert response.status_code == 200, response.content
    assert owner_client.get(f"{BASE}/account-minimums").json()["results"][0]["minimum"] == {
        "amount": "10000.00",
        "currency": "INR",
    }
    created = owner_client.post(
        f"{BASE}/planned-items",
        {
            "name": "Insurance",
            "direction": "out",
            "account_id": MAIN,
            "amount": {"amount": "12000", "currency": "INR"},
            "recurrence": "yearly",
            "first_date": "2026-12-20",
        },
        format="json",
        **key(),
    )
    assert created.status_code == 201, created.content
    item = created.json()
    assert item["label"] == "projection"
    listed = owner_client.get(f"{BASE}/planned-items").json()["results"]
    assert [i["id"] for i in listed] == [item["id"]]
    patched = owner_client.patch(
        f"{BASE}/planned-items/{item['id']}", {"state": "ended"}, format="json", **key()
    )
    assert patched.status_code == 200, patched.content
    assert (
        owner_client.patch(
            f"{BASE}/planned-items/{uuid.uuid4()}", {}, format="json", **key()
        ).status_code
        == 404
    )
    bad = owner_client.post(f"{BASE}/planned-items", {"nope": 1}, format="json", **key())
    assert bad.status_code == 400
    assert owner_client.post(f"{BASE}/planned-items", [], format="json", **key()).status_code == 400


def test_settings(owner_client: APIClient, shortfall: Any) -> None:
    assert owner_client.get(f"{BASE}/settings").json()["spend_history_months"] == 6
    response = owner_client.put(f"{BASE}/settings", {"stale_days": 40}, format="json")
    assert response.status_code == 200
    assert response.json()["stale_days"] == 40
    assert owner_client.put(f"{BASE}/settings", {"stale_days": 1}, format="json").status_code == 422
    assert owner_client.put(f"{BASE}/settings", {"zzz": 1}, format="json").status_code == 400


def test_scenarios(owner_client: APIClient, shortfall: Any) -> None:
    refresh(owner_client)
    created = owner_client.post(f"{BASE}/scenarios", {"name": "Skip rent"}, format="json", **key())
    assert created.status_code == 201
    sid = created.json()["id"]
    assert created.json()["label"] == "scenario"
    override = owner_client.post(
        f"{BASE}/scenarios/{sid}/overrides",
        {"kind": "pause_source", "source_ref": "obligation:rent", "from_date": "2026-12-01"},
        format="json",
        **key(),
    )
    assert override.status_code == 201, override.content
    extra = owner_client.post(
        f"{BASE}/scenarios/{sid}/planned-items",
        {
            "name": "Trip",
            "direction": "out",
            "account_id": SECOND,
            "amount": "5000",
            "recurrence": "one_off",
            "first_date": "2026-12-15",
        },
        format="json",
        **key(),
    )
    assert extra.status_code == 201, extra.content
    detail = owner_client.get(f"{BASE}/scenarios/{sid}").json()
    assert len(detail["overrides"]) == 1 and detail["overrides"][0]["applies"] is True
    assert len(detail["planned_items"]) == 1
    comparison = owner_client.get(f"{BASE}/scenarios/{sid}/comparison").json()
    assert comparison["base_unchanged"] is True
    assert comparison["label"] == "scenario"
    assert comparison["cleared_flags"]
    # The base forecast is untouched.
    assert owner_client.get(BASE).json()["open_flags"] == 1
    patched = owner_client.patch(
        f"{BASE}/scenarios/{sid}", {"state": "archived"}, format="json", **key()
    )
    assert patched.json()["state"] == "archived"
    assert owner_client.get(f"{BASE}/scenarios?state=archived").json()["results"]
    assert owner_client.get(f"{BASE}/scenarios?state=x").status_code == 400
    oid = detail["overrides"][0]["id"]
    assert owner_client.delete(f"{BASE}/scenarios/{sid}/overrides/{oid}").status_code == 204
    assert owner_client.get(f"{BASE}/scenarios/{uuid.uuid4()}").status_code == 404
    assert refresh(owner_client)["role"] == "current"
    assert runs.current() is not None


def test_accuracy_starts_empty(owner_client: APIClient, shortfall: Any) -> None:
    body = owner_client.get(f"{BASE}/accuracy").json()
    assert body["enough_history"] is False
    assert body["message"] == "Not enough history yet"
    assert owner_client.get(f"{BASE}/accuracy/records").json()["results"] == []


def test_another_household_sees_nothing(
    owner_client: APIClient, shortfall: Any, other_household: Any
) -> None:
    refresh(owner_client)
    other = APIClient()
    other.force_authenticate(other_household["owner"])
    activate_tenant(other_household["tenant"].id)
    assert other.get(BASE).status_code == 404
    assert other.get(f"{BASE}/flags").status_code == 404
    assert other.get(f"{BASE}/runs").json()["results"] == []
    assert other.get(f"{BASE}/planned-items").json()["results"] == []


def test_unauthenticated_is_refused() -> None:
    assert APIClient().get(BASE).status_code in (401, 403)
