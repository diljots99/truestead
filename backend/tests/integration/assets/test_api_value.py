"""US5 and US6 over HTTP: valuations, the assistant's proposals, feeds, vehicles and property."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

import pytest

from pfm.assets.application import valuations
from pfm.audit.application.services import AuditActor
from pfm.common.problems import Problem
from tests.integration.assets.conftest import Api, inr

pytestmark = pytest.mark.django_db


def test_depreciation_estimate_then_owner_valuation(api: Api, make_asset: Any) -> None:
    asset = make_asset(
        "60000.00", purchase_date="2024-11-10"
    )  # appliance: 15% default; 2 whole years
    cv = api.get(f"/assets/{asset['id']}/valuations").json()["current"]
    assert cv["method"] == "depreciation_estimate" and cv["value"] == inr("43350.00")
    api.patch("/asset-settings", {"depreciation_rates": {"appliance": "20"}})
    assert api.get(f"/assets/{asset['id']}/valuations").json()["current"]["value"] == inr(
        "38400.00"
    )
    r = api.post(
        f"/assets/{asset['id']}/valuations",
        {
            "value": "30000",
            "method": "owner_market_quote",
            "source": "resale listing",
            "value_date": "2026-11-20",
        },
    )
    assert r.status_code == 201 and r.json()["current"]["value"] == inr("30000.00")
    body = api.get(f"/assets/{asset['id']}/valuations").json()
    assert body["current"]["status"] == "Inferred" and body["current"]["stale"] is False
    assert body["items"][0]["method"] == "owner_market_quote"
    for bad in (
        {"value": "-1"},
        {"method": "magic"},
        {"source": " "},
        {"value_date": "2999-01-01"},
    ):
        payload = {
            "value": "1",
            "method": "owner_valuation",
            "source": "x",
            "value_date": "2026-11-20",
            **bad,
        }
        assert api.post(f"/assets/{asset['id']}/valuations", payload).status_code == 422


def test_unknown_value_is_never_zero_or_cost(api: Api, make_asset: Any) -> None:
    prop = make_asset("5000000.00", category="property", name="Flat")
    cv = api.get(f"/assets/{prop['id']}").json()["current_value"]
    assert (
        cv["unknown"] is True and "value" not in cv and cv["status"] == "Unknown" and cv["reason"]
    )
    values = api.get("/asset-values").json()
    assert values["unknown_count"] == 1 and values["unknown"][0]["name"] == "Flat"
    assert values["items"][0]["value"] is None and values["total_value_known"] == "0.00"
    assert values["items"][0]["revaluation"] is None


def test_asset_values_feed(api: Api, make_asset: Any) -> None:
    asset = make_asset("60000.00", purchase_date="2024-11-10")
    api.post(
        f"/assets/{asset['id']}/valuations",
        {"value": "45000", "method": "owner_valuation", "source": "me", "value_date": "2026-11-01"},
    )
    feed = api.get("/asset-values", as_of="2026-11-30", basis="legal").json()
    row = feed["items"][0]
    assert (
        row["value"] == "45000.00"
        and row["cost"] == "60000.00"
        and row["revaluation"] == "-15000.00"
    )
    assert feed["total_value_known"] == "45000.00" and feed["total_cost"] == "60000.00"


def test_research_brief_has_a_closed_field_set(api: Api, make_asset: Any, actor: Any) -> None:
    car = make_asset(
        "800000.00",
        category="vehicle",
        name="Hatchback",
        brand="Maruti",
        model="Swift",
        serial_number="CHASSIS123456",
    )
    api.put(
        f"/assets/{car['id']}/vehicle",
        {
            "registration_number": "MH12AB1234",
            "fuel_type": "petrol",
            "manufacture_year": 2022,
            "odometer_km": 20000,
        },
    )
    brief = api.get(f"/assets/{car['id']}/research-brief").json()
    assert set(brief) == {
        "asset_id",
        "category",
        "name",
        "brand",
        "model",
        "purchase_year",
        "currency",
        "fuel_type",
        "variant",
        "manufacture_year",
        "odometer_km",
        "registration_state_code",
    }
    assert brief["registration_state_code"] == "MH"
    text = str(brief)
    assert "CHASSIS" not in text and "1234" not in text and str(actor.person_id) not in text


def test_proposal_flow_only_a_person_accepts(api: Api, make_asset: Any, household: Any) -> None:
    asset = make_asset("60000.00")
    url = f"/assets/{asset['id']}/valuation-proposals"
    payload = {
        "proposed_value": "41000",
        "method_note": "Comparable listings",
        "source": "olx.example",
        "source_date": "2026-11-25",
    }
    created = api.client.post(
        f"/api/v1{url}",
        payload,
        format="json",
        HTTP_IDEMPOTENCY_KEY="prop-1",
        HTTP_X_PRINCIPAL_TYPE="assistant",
    )
    assert created.status_code == 201 and created.json()["submitted_by_principal"] == "assistant"
    pid = created.json()["id"]
    assert (
        api.get(f"/assets/{asset['id']}").json()["current_value"]["method"]
        == "depreciation_estimate"
    )  # not yet
    refused = api.client.post(
        f"/api/v1/valuation-proposals/{pid}/accept",
        {},
        format="json",
        HTTP_X_PRINCIPAL_TYPE="assistant",
    )
    assert refused.status_code == 422 and refused.json()["code"] == "person_required"
    ok = api.post(f"/valuation-proposals/{pid}/accept")
    assert ok.status_code == 200 and ok.json()["state"] == "accepted"
    cv = api.get(f"/assets/{asset['id']}").json()["current_value"]
    assert (
        cv["method"] == "assistant_estimate"
        and cv["value"] == inr("41000.00")
        and cv["status"] == "Inferred"
    )
    assert api.post(f"/valuation-proposals/{pid}/accept").status_code == 409
    other = api.post(url, {**payload, "proposed_value": "1"}).json()["id"]
    assert api.post(f"/valuation-proposals/{other}/reject").json()["state"] == "rejected"
    assert api.post(f"/valuation-proposals/{other}/reject").status_code == 409
    assert len(api.get(url).json()["items"]) == 2
    assert api.post(url, {**payload, "method_note": " "}).status_code == 422
    assert api.post(url, {**payload, "proposed_value": "-1"}).status_code == 422
    assert api.post(f"/valuation-proposals/{uuid.uuid4()}/accept").status_code == 404
    rejected = api.client.post(
        f"/api/v1/valuation-proposals/{other}/reject",
        {},
        format="json",
        HTTP_X_PRINCIPAL_TYPE="assistant",
    )
    assert rejected.status_code == 422


def test_proposals_expire_after_ninety_days(
    api: Api, make_asset: Any, audit: AuditActor, actor: Any
) -> None:
    from pfm.assets.infrastructure.models import Asset, AssetValuationProposal

    asset = Asset.objects.get(id=make_asset()["id"])
    prop = valuations.submit_proposal(audit, asset, 1, "m", "s", dt.date(2026, 11, 1), "assistant")
    assert valuations.expire_stale(dt.date(2026, 12, 1)) == 0
    AssetValuationProposal.objects.filter(id=prop.id).update(
        created_at=dt.datetime(2026, 8, 1, tzinfo=dt.UTC)
    )
    assert valuations.expire_stale(dt.date(2026, 12, 1)) == 1
    assert AssetValuationProposal.objects.get(id=prop.id).state == "expired"
    with pytest.raises(Problem):
        valuations.accept(
            actor, AuditActor("assistant", "x"), AssetValuationProposal.objects.get(id=prop.id)
        )


def test_vehicle_details_and_expiries(api: Api, make_asset: Any) -> None:
    car = make_asset("800000.00", category="vehicle", name="Car")
    v = api.put(
        f"/assets/{car['id']}/vehicle",
        {
            "registration_number": "KA01XY9999",
            "fuel_type": "diesel",
            "variant": "ZXi",
            "odometer_date": "2026-11-01",
            "insurance_policy_id": str(uuid.uuid4()),
        },
    ).json()
    assert (
        v["registration_masked"] == "******9999"
        and "KA01" not in str(v)
        and v["registration_state_code"] == "KA"
    )
    assert api.put(f"/assets/{car['id']}/vehicle", {"fuel_type": "steam"}).status_code == 422
    assert (
        api.put(f"/assets/{car['id']}/vehicle", {"registration_state_code": "TN"}).json()[
            "registration_state_code"
        ]
        == "TN"
    )
    other = make_asset("5000.00", name="Fan")
    assert (
        api.put(f"/assets/{other['id']}/vehicle", {"fuel_type": "petrol"}).json()["code"]
        == "wrong_category"
    )
    url = f"/assets/{car['id']}/expiries"
    first = api.post(url, {"kind": "insurance", "due_date": "2026-12-10"}).json()
    assert first["state"] == "due_soon" and first["days_left"] == 10
    assert (
        api.post(url, {"kind": "pollution", "due_date": "2026-11-01"}).json()["state"] == "expired"
    )
    renewed = api.post(
        url, {"kind": "insurance", "due_date": "2027-12-20", "supersedes_id": first["id"]}
    )
    assert renewed.status_code == 201
    assert (
        api.post(
            url, {"kind": "insurance", "due_date": "2028-12-20", "supersedes_id": first["id"]}
        ).status_code
        == 422
    )
    assert (
        api.post(
            url, {"kind": "insurance", "due_date": "2028-12-20", "supersedes_id": str(uuid.uuid4())}
        ).status_code
        == 404
    )
    assert api.post(url, {"kind": "tax", "due_date": "2028-12-20"}).status_code == 422
    items = api.get(url).json()["items"]
    assert [i["kind"] for i in items] == ["pollution", "insurance"] and items[1][
        "due_date"
    ] == "2027-12-20"
    assert (
        api.post(
            f"/assets/{other['id']}/expiries", {"kind": "insurance", "due_date": "2027-01-01"}
        ).status_code
        == 422
    )
    feed = api.get("/asset-reminders", **{"to": "2027-01-31"}).json()["items"]
    assert feed == []  # the old insurance date was renewed; the pollution date is already past
    later = api.get("/asset-reminders", **{"from": "2027-11-01", "to": "2027-12-31"}).json()[
        "items"
    ]
    assert [(i["kind"], i["due_date"]) for i in later] == [("expiry_insurance", "2027-12-20")]


def test_property_details_sealed_address(api: Api, make_asset: Any) -> None:
    flat = make_asset("8055000.00", category="property", name="Flat 4B")
    p = api.put(
        f"/assets/{flat['id']}/property",
        {
            "property_type": "flat",
            "address": "4B Sunrise Apts, Pune",
            "city": "Pune",
            "locality": "Baner",
            "pin_code": "411045",
            "area_sqft": "950.50",
        },
    ).json()
    assert p["address_set"] is True and "Sunrise" not in str(p) and p["area_sqft"] == "950.50"
    assert api.get(f"/assets/{flat['id']}").json()["cost"] == inr("8055000.00")
    assert api.put(f"/assets/{flat['id']}/property", {"property_type": "castle"}).status_code == 422
    assert (
        api.put(
            f"/assets/{flat['id']}/property",
            {"area_sqft": "", "insurance_policy_id": str(uuid.uuid4())},
        ).status_code
        == 200
    )
    brief = api.get(f"/assets/{flat['id']}/research-brief").json()
    assert brief["city"] == "Pune" and "address" not in brief and brief["property_type"] == "flat"
    other = make_asset("5000.00", name="Fan")
    assert api.put(f"/assets/{other['id']}/property", {"city": "X"}).status_code == 422
    exp = api.post(f"/assets/{flat['id']}/expiries", {"kind": "other", "due_date": "2027-03-31"})
    assert exp.status_code == 201
