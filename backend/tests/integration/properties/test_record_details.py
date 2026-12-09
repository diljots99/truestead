"""Property record details (025): electricity connection details and running costs.

All values here are invented."""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.properties.infrastructure import models as m

pytestmark = pytest.mark.django_db
B = "/api/v1"
CONNECTION = {
    "kind": "main",
    "utility": "electricity",
    "identifier": "ACC-4455-6677",
    "provider": "Test Power Board",
    "office": "North circle, Division 3",
    "name_on_bill": "A. Example",
    "tariff_category": "Domestic",
    "sanctioned_load_kw": "4.986",
    "connected_on": "2021-05-28",
    "meter_number": "MTR-12345",
    "previous_identifier": "OLD-998877",
    "note": "Net meter with rooftop solar",
}


def send(c: APIClient, verb: str, url: str, body: dict[str, Any] | None = None) -> Any:
    return getattr(c, verb)(f"{B}{url}", body or {}, format="json")


def test_connection_details_round_trip_masked(
    owner_client: APIClient, prop: m.ManagedProperty
) -> None:
    r = send(owner_client, "post", f"/properties/{prop.id}/meters", CONNECTION)
    assert r.status_code == 201
    item = owner_client.get(f"{B}/properties/{prop.id}/meters").json()["items"][0]
    assert item["identifier"] == "••••6677" and item["meter_number"] == "••••2345"
    assert item["previous_identifier"] == "••••8877" and item["active"] is True
    assert item["provider"] == "Test Power Board" and item["sanctioned_load_kw"] == "4.986"
    assert item["connected_on"] == "2021-05-28" and item["note"].startswith("Net meter")
    assert "ACC-4455" not in str(item) and "MTR-12345" not in str(item)
    row = m.Meter.objects.get()
    assert b"MTR-12345" not in bytes(row.meter_number_ciphertext or b"")


def test_update_and_clear_details(owner_client: APIClient, prop: m.ManagedProperty) -> None:
    mid = send(owner_client, "post", f"/properties/{prop.id}/meters", CONNECTION).json()["id"]
    r = send(
        owner_client,
        "patch",
        f"/meters/{mid}",
        {"provider": "", "meter_number": "", "sanctioned_load_kw": None, "connected_on": "",
         "note": None, "active": False, "ignored": 1},
    )  # fmt: skip
    out = r.json()
    assert r.status_code == 200 and out["provider"] is None and out["meter_number"] is None
    assert out["sanctioned_load_kw"] is None and out["connected_on"] is None
    assert out["note"] == "" and out["active"] is False and out["office"]
    again = send(owner_client, "patch", f"/meters/{mid}", {"tariff_category": "Commercial"})
    assert again.json()["tariff_category"] == "Commercial" and again.json()["active"] is False


@pytest.mark.parametrize(
    "bad",
    [
        {"provider": "x" * 81},
        {"sanctioned_load_kw": "lots"},
        {"sanctioned_load_kw": "0"},
        {"sanctioned_load_kw": "NaN"},
        {"sanctioned_load_kw": "Infinity"},
        {"sanctioned_load_kw": "1e30"},
        {"connected_on": "last year"},
    ],
)
def test_bad_connection_details_refused(
    owner_client: APIClient, prop: m.ManagedProperty, bad: dict[str, Any]
) -> None:
    mid = send(owner_client, "post", f"/properties/{prop.id}/meters", CONNECTION).json()["id"]
    assert send(owner_client, "patch", f"/meters/{mid}", bad).status_code == 422
    plain = {"kind": "main", "utility": "water", **bad}
    assert send(owner_client, "post", f"/properties/{prop.id}/meters", plain).status_code == 422
    assert send(owner_client, "patch", f"/meters/{mid}", {}).status_code == 200


def test_running_costs(owner_client: APIClient, prop: m.ManagedProperty, unit: m.Unit) -> None:
    url = f"/properties/{prop.id}/running-costs"
    society = send(
        owner_client,
        "post",
        url,
        {"kind": "society", "provider": "Test Residents Association", "monthly_amount": "1500",
         "payer": "owner", "unit_id": str(unit.id)},
    )  # fmt: skip
    assert society.status_code == 201 and society.json()["monthly_amount"] == "1500.0000"
    internet = send(
        owner_client,
        "post",
        url,
        {"kind": "internet", "provider": "Test Fibre", "reference": "TF-000123"},
    ).json()
    assert internet["monthly_amount"] is None and internet["payer"] == "unknown"
    assert internet["reference"] == "••••0123" and "TF-000" not in str(internet)
    listed = owner_client.get(f"{B}{url}").json()["items"]
    assert [x["kind"] for x in listed] == ["internet", "society"]
    r = send(
        owner_client,
        "patch",
        f"/running-costs/{internet['id']}",
        {"monthly_amount": "588.82", "payer": "tenant", "reference": "", "note": "n",
         "active": False, "kind": "other", "provider": " P "},
    )  # fmt: skip
    out = r.json()
    assert out["monthly_amount"] == "588.8200" and out["reference"] is None
    assert out["payer"] == "tenant" and out["active"] is False and out["provider"] == "P"
    cleared = send(
        owner_client, "patch", f"/running-costs/{internet['id']}", {"monthly_amount": ""}
    )
    assert cleared.json()["monthly_amount"] is None


@pytest.mark.parametrize(
    "bad",
    [
        {"kind": "garden"},
        {"kind": "society", "payer": "landlord"},
        {"kind": "society", "monthly_amount": "-1"},
        {"kind": "society", "monthly_amount": "abc"},
        {"kind": "society", "monthly_amount": "NaN"},
        {"kind": "society", "monthly_amount": "1e30"},
        {"kind": "society", "active": "false"},
        {"kind": "society", "provider": "p" * 121},
    ],
)
def test_bad_running_costs_refused(
    owner_client: APIClient, prop: m.ManagedProperty, bad: dict[str, Any]
) -> None:
    assert (
        send(owner_client, "post", f"/properties/{prop.id}/running-costs", bad).status_code == 422
    )
    ok = send(owner_client, "post", f"/properties/{prop.id}/running-costs", {"kind": "other"})
    patch = {k: v for k, v in bad.items() if k != "kind"} or {"kind": "garden"}
    assert (
        send(owner_client, "patch", f"/running-costs/{ok.json()['id']}", patch).status_code == 422
    )


def test_unknown_ids_are_not_found(owner_client: APIClient, prop: m.ManagedProperty) -> None:
    import uuid

    other = str(uuid.uuid4())
    assert send(owner_client, "patch", f"/running-costs/{other}", {}).status_code == 404
    assert send(owner_client, "patch", f"/meters/{other}", {}).status_code == 404
    mid = send(owner_client, "post", f"/properties/{prop.id}/meters", CONNECTION).json()["id"]
    assert send(owner_client, "patch", f"/meters/{mid}", {"active": "false"}).status_code == 422
    body = {"kind": "other", "unit_id": other}
    assert (
        send(owner_client, "post", f"/properties/{prop.id}/running-costs", body).status_code == 404
    )
