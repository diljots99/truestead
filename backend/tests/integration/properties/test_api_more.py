from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal as D
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.properties.application import ports
from pfm.properties.infrastructure import models as m
from tests.fakes.properties_ports import Fakes

pytestmark = pytest.mark.django_db
B = "/api/v1"


def post(c: APIClient, url: str, body: dict[str, Any] | None = None) -> Any:
    return c.post(f"{B}{url}", body or {}, format="json")


def test_meters_and_utility_billing(
    owner_client: APIClient, prop: m.ManagedProperty, unit: m.Unit
) -> None:
    r = post(
        owner_client,
        f"/properties/{prop.id}/meters",
        {
            "kind": "sub",
            "utility": "electricity",
            "unit_id": str(unit.id),
            "identifier": "EB998877",
        },
    )
    assert r.status_code == 201
    mid = r.json()["id"]
    listed = owner_client.get(f"{B}/properties/{prop.id}/meters").json()["items"]
    assert listed[0]["identifier"] == "••••8877"
    for d, v in (("2026-10-31", "4210"), ("2026-11-30", "4390")):
        assert (
            post(
                owner_client, f"/meters/{mid}/readings", {"reading_date": d, "value": v}
            ).status_code
            == 201
        )
    assert (
        post(
            owner_client, f"/meters/{mid}/readings", {"reading_date": "2026-12-05", "value": "1"}
        ).status_code
        == 422
    )
    body = {
        "utility": "electricity",
        "period_start": "2026-11-01",
        "period_end": "2026-11-30",
        "flat_rate": "8",
    }
    dry = post(owner_client, f"/properties/{prop.id}/utility-billing", {**body, "dry_run": True})
    assert dry.status_code == 200 and dry.json()["lines"][0]["amount"] == "1440.00"
    assert post(owner_client, f"/properties/{prop.id}/utility-billing", body).status_code == 201
    assert post(owner_client, f"/properties/{prop.id}/utility-billing", body).status_code == 409


def test_bills_endpoints(owner_client: APIClient, tenancy: m.Tenancy) -> None:
    r = post(owner_client, f"/tenancies/{tenancy.id}/bills", {"period": "2026-12-01"})
    assert r.status_code == 201 and r.json()["lines"][0]["kind"] == "rent"
    bid = r.json()["id"]
    issued = post(owner_client, f"/bills/{bid}/issue")
    assert issued.json()["number"] == 1 and issued.json()["status"] == "issued"
    assert owner_client.get(f"{B}/tenancies/{tenancy.id}/bills").json()["items"][0]["id"] == bid
    assert post(owner_client, f"/bills/{bid}/void", {"reason": ""}).status_code == 422
    assert post(owner_client, f"/bills/{bid}/void", {"reason": "oops"}).json()["status"] == "void"


def test_tickets_staff_vendors_endpoints(owner_client: APIClient, prop: m.ManagedProperty) -> None:
    r = post(owner_client, f"/properties/{prop.id}/tickets", {"issue": "Leak", "priority": "high"})
    assert r.status_code == 201
    tid = r.json()["id"]
    assert owner_client.get(f"{B}/properties/{prop.id}/tickets").json()["items"][0]["id"] == tid
    assert owner_client.get(f"{B}/tickets/{tid}").json()["status"] == "open"
    assert (
        post(owner_client, f"/tickets/{tid}/transition", {"to": "approved"}).json()["status"]
        == "approved"
    )
    assert post(owner_client, f"/tickets/{tid}/transition", {"to": "done"}).status_code == 409
    s = post(
        owner_client,
        "/staff",
        {"name": "Ram", "role": "caretaker", "pay_amount": "12000", "id_number": "123456789012"},
    )
    assert s.status_code == 201
    assert owner_client.get(f"{B}/staff").json()["items"][0]["id_number"] == "••••9012"
    assert (
        post(
            owner_client,
            "/vendors",
            {"name": "Plumb", "services": ["plumbing"], "contact": "9811122233"},
        ).status_code
        == 201
    )
    assert owner_client.get(f"{B}/vendors").json()["items"][0]["contact"] == "••••2233"


def test_pnl_endpoint(owner_client: APIClient, prop: m.ManagedProperty, fakes: Fakes) -> None:
    on = dt.date(2026, 8, 1)
    fakes.lines = [
        ports.PropertyLine(uuid.uuid4(), "income", "rent", D("300000"), on),
        ports.PropertyLine(uuid.uuid4(), "expense", "repairs", D("88000"), on),
    ]
    fakes.valuation_value = ports.Valuation(
        D("8000000"), None, "Owner estimate", dt.date(2026, 10, 1)
    )
    res = owner_client.get(
        f"{B}/properties/{prop.id}/pnl?view=share&from=2026-04-01&to=2027-03-31"
    ).json()
    assert (
        res["noi"] == "212000.00" and res["gross_yield"] == "3.75" and res["label"] == "Calculation"
    )
    assert res["valuation"]["source"] == "Owner estimate" and res["unknown"]["yield"] is False
    assert sum(D(v) for v in res["by_person"].values()) == D("300000.00")
    fakes.valuation_value = ports.Valuation(None, None, None, None)
    unknown = owner_client.get(f"{B}/properties/{prop.id}/pnl").json()
    assert unknown["gross_yield"] is None and unknown["unknown"]["yield"] is True


def test_tenancy_list_with_arrears(
    owner_client: APIClient, prop: m.ManagedProperty, tenancy: m.Tenancy
) -> None:
    items = owner_client.get(f"{B}/properties/{prop.id}/tenancies").json()["items"]
    assert items[0]["id"] == str(tenancy.id) and items[0]["unit_name"] == "Flat A"
    assert items[0]["arrears_total"] == "0.00"
