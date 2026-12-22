from __future__ import annotations

import uuid
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.properties.application import ports
from tests.fakes.properties_ports import Fakes

pytestmark = pytest.mark.django_db
BASE = "/api/v1"


def test_property_to_settlement_flow(owner_client: APIClient, fakes: Fakes) -> None:
    asset = uuid.uuid4()
    fakes.assets[asset] = ports.AssetInfo(asset, "Flat 4B", ())
    person = str(uuid.uuid4())
    r = owner_client.post(
        f"{BASE}/properties",
        {"asset_id": str(asset), "use": "let_out", "person_in_charge_id": person},
        format="json",
    )
    assert r.status_code == 201, r.content
    pid = r.json()["id"]
    assert (
        owner_client.post(
            f"{BASE}/properties",
            {"asset_id": str(asset), "use": "let_out", "person_in_charge_id": person},
            format="json",
        ).status_code
        == 409
    )
    assert owner_client.get(f"{BASE}/properties").json()["items"][0]["name"] == "Flat 4B"
    assert (
        owner_client.patch(f"{BASE}/properties/{pid}", {"use": "vacant"}, format="json").status_code
        == 200
    )
    u = owner_client.post(
        f"{BASE}/properties/{pid}/units",
        {"name": "A", "type": "flat", "asking_rent": "30000"},
        format="json",
    ).json()
    assert owner_client.get(f"{BASE}/properties/{pid}/units").json()["items"][0]["id"] == u["id"]
    assert owner_client.get(f"{BASE}/properties/{pid}").json()["occupancy"] == {u["id"]: "vacant"}
    s = owner_client.put(
        f"{BASE}/properties/{pid}/shares",
        {
            "kind": "income",
            "effective_from": "2026-04-01",
            "reason": "x",
            "shares": [{"person_id": person, "percent": "100"}],
        },
        format="json",
    )
    assert s.status_code == 204
    assert (
        owner_client.get(f"{BASE}/properties/{pid}/shares").json()["income"]["basis"]
        == "responsibility"
    )
    body: dict[str, Any] = {
        "unit_id": u["id"], "start_date": "2026-11-01", "collection_account_id": str(uuid.uuid4()),
        "collecting_person_id": person, "deposit_amount": "75000",
        "tenant": {"person_id": person, "name": "Asha", "phone": "9800012345"},
        "term": {"base_rent": "25000", "due_day": 5},
    }  # fmt: skip
    t = owner_client.post(f"{BASE}/properties/{pid}/tenancies", body, format="json")
    assert t.status_code == 201 and t.json()["tenant"]["phone"] == "••••2345"
    tid = t.json()["id"]
    assert (
        owner_client.post(f"{BASE}/properties/{pid}/tenancies", body, format="json").status_code
        == 409
    )
    assert owner_client.get(f"{BASE}/tenancies/{tid}").status_code == 200
    rent = owner_client.get(f"{BASE}/tenancies/{tid}/rent").json()
    assert rent["items"][0]["amount"] == "25000.0000" and rent["items"][0]["status"] == "overdue"
    acct = uuid.UUID(body["collection_account_id"])
    entry = fakes.add_credit(acct, "25000", __import__("datetime").date(2026, 11, 6))
    assert (
        owner_client.post(
            f"{BASE}/tenancies/{tid}/rent-matches", {"entry_id": str(entry)}, format="json"
        ).status_code
        == 201
    )
    assert owner_client.post(
        f"{BASE}/tenancies/{tid}/rent-matches/reverse", {"entry_id": str(entry)}, format="json"
    ).json() == {"reversed": 1}
    assert (
        owner_client.post(
            f"{BASE}/tenancies/{tid}/deposit",
            {"amount": "75000", "on": "2026-11-01"},
            format="json",
        ).status_code
        == 201
    )
    assert owner_client.get(f"{BASE}/tenancies/{tid}/deposit").json()["held"] == "75000.0000"
    mo = {"moved_out_on": "2026-11-30", "deductions": [{"kind": "cost", "amount": "11500"}]}
    assert (
        owner_client.post(f"{BASE}/tenancies/{tid}/move-out", mo, format="json").status_code == 201
    )
    done = owner_client.post(f"{BASE}/tenancies/{tid}/move-out/settle", {}, format="json").json()
    assert done == {"refund": "63500.0000", "shortfall": "0"} or done["refund"].startswith("63500")


def test_errors_and_access(owner_client: APIClient, member: Any, fakes: Fakes) -> None:
    assert owner_client.get(f"{BASE}/properties/{uuid.uuid4()}").status_code == 404
    assert (
        owner_client.post(f"{BASE}/properties", {"asset_id": "nope"}, format="json").status_code
        == 422
    )
    assert (
        owner_client.post(
            f"{BASE}/properties",
            {
                "asset_id": str(uuid.uuid4()),
                "use": "let_out",
                "person_in_charge_id": str(uuid.uuid4()),
            },
            format="json",
        ).status_code
        == 404
    )
    client, _ = member
    assert client.get(f"{BASE}/properties").status_code == 403
    assert APIClient().get(f"{BASE}/properties").status_code in (401, 403)
    ports.bind("ledger", None)
    assert (
        owner_client.post(
            f"{BASE}/tenancies/{uuid.uuid4()}/rent-matches",
            {"entry_id": str(uuid.uuid4())},
            format="json",
        ).status_code
        == 404
    )


def test_portfolio_answers_what_the_single_routes_answer(
    owner_client: APIClient, tenancy: Any, django_assert_max_num_queries: Any
) -> None:
    pid = str(tenancy.unit.property_id)
    with django_assert_max_num_queries(60):
        out = owner_client.get(f"{BASE}/property-portfolio").json()
    assert [p["id"] for p in out["properties"]] == [pid]
    scope = out["scopes"][0]

    def get(path: str) -> Any:
        return owner_client.get(f"{BASE}{path}").json()

    for name in ("units", "tickets", "meters"):
        assert scope[name] == get(f"/properties/{pid}/{name}")["items"]
    row = scope["tenancies"][0]
    nested = {k: row.pop(k) for k in ("rent", "deposit", "receipts", "bills")}
    assert row == get(f"/properties/{pid}/tenancies")["items"][0]
    assert nested["rent"] == get(f"/tenancies/{tenancy.id}/rent")
    assert nested["deposit"] == get(f"/tenancies/{tenancy.id}/deposit")
    assert nested["receipts"] == get(f"/tenancies/{tenancy.id}/rent-receipts")
    assert nested["bills"] == get(f"/tenancies/{tenancy.id}/bills")["items"]
    assert get(f"/property-portfolio?property_id={pid}")["scopes"][0]["property_id"] == pid


def test_portfolio_rejects_an_unknown_property(owner_client: APIClient, fakes: Fakes) -> None:
    missing = owner_client.get(f"{BASE}/property-portfolio?property_id={uuid.uuid4()}")
    assert missing.status_code == 404
    assert owner_client.get(f"{BASE}/property-portfolio?property_id=x").status_code == 422
    assert owner_client.get(f"{BASE}/property-portfolio").json() == {"properties": [], "scopes": []}
