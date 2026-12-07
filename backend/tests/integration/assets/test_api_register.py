"""US1 over HTTP: register, list, search, candidates, holders, fundings, readings, settings."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

import pytest

from pfm.assets.application import readings
from tests.integration.assets.conftest import Api, inr

pytestmark = pytest.mark.django_db


def test_register_returns_cost_value_and_masked_serial(api: Api, make_asset: Any) -> None:
    asset = make_asset("60000.00", serial_number="SN-ABCD-9876", brand="LG", model="FHM")
    assert asset["cost"] == inr("60000.00")
    assert asset["serial_last4"] == "9876" and "serial_number" not in asset
    assert asset["cost_source"] == "purchase_transaction" and asset["capitalised"]
    assert asset["current_value"]["unknown"] is False  # a depreciation estimate, labelled
    assert asset["current_value"]["label"] == "Estimate"
    assert asset["coverage"]["status"] == "unknown" and not asset["coverage"]["has_cover"]
    assert asset["holders"][0]["legal_pct"] == "100.0000"
    detail = api.get(f"/assets/{asset['id']}").json()
    assert detail["purchase_links"][0]["kind"] == "reclassification"


def test_list_search_filter_totals(api: Api, make_asset: Any, spend: Any) -> None:
    a = make_asset("60000.00", name="Washing machine", serial_number="SN-0001-1111")
    _, line = spend("25000.00")
    api.post(
        "/assets", {"category": "other", "name": "Telescope", "capitalise_mode": "warranty_only"}
    )
    body = api.get("/assets").json()
    assert len(body["items"]) == 2
    totals = body["totals"]
    assert totals["unknown_value_count"] == 1 and "excludes" in totals["note"]
    assert totals["cost"] == inr("60000.00")
    assert [i["name"] for i in api.get("/assets", q="washing").json()["items"]] == [
        "Washing machine"
    ]
    assert [i["id"] for i in api.get("/assets", serial="sn-0001-1111").json()["items"]] == [a["id"]]
    assert api.get("/assets", category="other").json()["items"][0]["name"] == "Telescope"
    assert api.get("/assets", state="closed").json()["items"] == []
    _ = line


def test_candidates_show_remaining_and_loan_lines(api: Api, make_asset: Any, spend: Any) -> None:
    _, line = spend("50000.00", description="Croma TV")
    first = api.get("/purchase-candidates").json()["items"]
    assert first[0]["remaining"] == inr("50000.00")
    api.post(
        "/assets",
        {
            "category": "electronics",
            "name": "TV",
            "capitalise_mode": "from_purchase",
            "lines": [{"line_id": str(line.id), "amount": inr("20000.00")}],
        },
    )
    after = api.get("/purchase-candidates", q="croma").json()["items"]
    assert after[0]["remaining"] == inr("30000.00")
    assert api.get("/purchase-candidates", q="nothing-here").json()["items"] == []


def test_double_capitalisation_is_refused(api: Api, spend: Any) -> None:
    _, line = spend("10000.00")
    body = {
        "category": "other",
        "name": "Thing",
        "capitalise_mode": "from_purchase",
        "lines": [{"line_id": str(line.id), "amount": inr("10000.00")}],
    }
    assert api.post("/assets", body).status_code == 201
    again = api.post("/assets", {**body, "name": "Again"})
    assert again.status_code == 422 and again.json()["code"] == "exceeds_remaining"


def test_validation_problems(api: Api, spend: Any) -> None:
    _, line = spend("1000.00")
    ok = {"category": "other", "name": "X", "capitalise_mode": "warranty_only"}
    assert api.post("/assets", {**ok, "bogus": 1}).json()["code"] == "unknown_field"
    assert api.post("/assets", {**ok, "category": "boat"}).status_code == 422
    assert api.post("/assets", {**ok, "name": " "}).status_code == 422
    assert api.post("/assets", {**ok, "capitalise_mode": "nope"}).status_code == 422
    assert api.post("/assets", {**ok, "purchase_date": "2999-01-01"}).status_code == 422
    assert api.post("/assets", {**ok, "capitalise_mode": "from_purchase"}).status_code == 422
    assert api.post("/assets", {**ok, "capitalise_mode": "opening"}).status_code == 422
    assert api.post("/assets", {**ok, "lines": [{"line_id": str(line.id)}]}).status_code == 422
    dup = {
        **ok,
        "capitalise_mode": "from_purchase",
        "lines": [{"line_id": str(line.id)}, {"line_id": str(line.id)}],
    }
    assert api.post("/assets", dup).status_code == 422
    assert (
        api.post(
            "/assets", {**ok, "capitalise_mode": "from_purchase", "lines": [{"x": 1}]}
        ).status_code
        == 422
    )
    assert (
        api.post("/assets", {**ok, "name": "Gold bangles"}).json()["code"]
        == "gold_belongs_in_investments"
    )
    assert (
        api.post("/assets", {**ok, "gold_jewellery": True}).json()["code"]
        == "gold_belongs_in_investments"
    )
    assert api.post("/assets", {**ok, "lines": [{"line_id": str(uuid.uuid4())}]}).status_code == 422
    missing = api.post(
        "/assets",
        {**ok, "capitalise_mode": "from_purchase", "lines": [{"line_id": str(uuid.uuid4())}]},
    )
    assert missing.status_code == 404


def test_idempotency_key_replays(owner_client: Any, spend: Any) -> None:
    body = {"category": "other", "name": "Once", "capitalise_mode": "warranty_only"}
    first = owner_client.post(
        "/api/v1/assets", body, format="json", HTTP_IDEMPOTENCY_KEY="same-key-1"
    )
    second = owner_client.post(
        "/api/v1/assets", body, format="json", HTTP_IDEMPOTENCY_KEY="same-key-1"
    )
    assert first.json()["id"] == second.json()["id"]


def test_patch_and_notfound(api: Api, make_asset: Any) -> None:
    asset = make_asset()
    changed = api.patch(
        f"/assets/{asset['id']}", {"name": "Washer", "serial_number": "ZZ-00001234"}
    ).json()
    assert changed["name"] == "Washer" and changed["serial_last4"] == "1234"
    assert api.patch(f"/assets/{asset['id']}", {"cost": 1}).status_code == 422
    assert api.get(f"/assets/{uuid.uuid4()}").status_code == 404


def test_add_purchase_capitalises_warranty_only_and_components(api: Api, spend: Any) -> None:
    created = api.post(
        "/assets", {"category": "furniture", "name": "Sofa", "capitalise_mode": "warranty_only"}
    ).json()
    assert created["cost"] is None and created["ledger_account_id"] is None
    _, line = spend("30000.00")
    _, line2 = spend("2000.00", description="Sofa delivery")
    r = api.post(
        f"/assets/{created['id']}/purchases",
        {
            "lines": [{"line_id": str(line.id), "amount": inr("30000.00")}],
            "cost_components": [{"kind": "item_price", "amount": inr("30000.00")}],
        },
    )
    assert r.status_code == 201 and r.json()["cost"] == inr("30000.00")
    topup = api.post(f"/assets/{created['id']}/purchases", {"lines": [{"line_id": str(line2.id)}]})
    assert topup.json()["code"] == "components_mismatch"
    ok = api.post(
        f"/assets/{created['id']}/purchases",
        {
            "lines": [{"line_id": str(line2.id)}],
            "cost_components": [
                {"kind": "item_price", "amount": inr("30000.00")},
                {"kind": "delivery", "amount": inr("2000.00")},
            ],
        },
    )
    assert ok.json()["cost"] == inr("32000.00") and len(ok.json()["cost_components"]) == 2
    assert api.post(f"/assets/{created['id']}/purchases", {"lines": []}).status_code == 422


def test_holders_versions_and_my_cost(
    api: Api, make_asset: Any, household: Any, actor: Any
) -> None:
    from pfm.identity.infrastructure.models import Person

    spouse = Person.objects.create(display_name="Spouse")
    asset = make_asset("60000.00")
    owner = str(actor.person_id)
    bad = api.post(
        f"/assets/{asset['id']}/holders",
        {
            "shares": [
                {"person_id": owner, "legal_pct": "60"},
                {"person_id": str(spouse.id), "legal_pct": "30"},
            ]
        },
    )
    assert bad.status_code == 422 and bad.json()["code"] == "shares_not_100"
    good = api.post(
        f"/assets/{asset['id']}/holders",
        {
            "shares": [
                {"person_id": owner, "legal_pct": "100", "responsibility_pct": "50"},
                {"person_id": str(spouse.id), "legal_pct": "0", "responsibility_pct": "50"},
            ]
        },
    )
    assert good.status_code == 201
    detail = api.get(f"/assets/{asset['id']}").json()
    assert detail["my_cost"] == inr("30000.00")  # responsibility 50%
    assert len(detail["holders"]) == 2


def test_fundings(api: Api, make_asset: Any) -> None:
    asset = make_asset()
    loan = str(uuid.uuid4())
    assert (
        api.post(
            f"/assets/{asset['id']}/fundings", {"kind": "loan", "external_id": loan}
        ).status_code
        == 201
    )
    api.post(f"/assets/{asset['id']}/fundings", {"kind": "loan", "external_id": loan})
    assert len(api.get(f"/assets/{asset['id']}").json()["fundings"]) == 1
    assert (
        api.post(
            f"/assets/{asset['id']}/fundings", {"kind": "gift", "external_id": loan}
        ).status_code
        == 422
    )


def test_document_readings_port(api: Api) -> None:
    doc = str(uuid.uuid4())
    assert api.post("/asset-document-readings", {"document_id": doc}).status_code == 503

    class Reader:
        def read(self, document_id: uuid.UUID) -> dict[str, Any]:
            return {"name": "Fridge", "total": "41000.00"}

    readings.set_reader(Reader())
    try:
        out = api.post(
            "/asset-document-readings", {"document_id": doc, "transaction_total": "40000.00"}
        ).json()
        assert out["suggestions"]["name"] == "Fridge" and out["total_difference"] == "1000.00"
        assert out["stored"] is False
        none = api.post("/asset-document-readings", {"document_id": doc}).json()
        assert none["total_difference"] is None
    finally:
        readings.set_reader(None)


def test_settings_roundtrip(api: Api) -> None:
    s = api.get("/asset-settings").json()
    assert s["capitalisation_threshold"] == inr("10000.00") and s["warranty_lead_days"] == 30
    assert len(s["durable_category_ids"]) == 4
    assert s["depreciation_rates"]["property"] is None
    out = api.patch(
        "/asset-settings",
        {
            "capitalisation_threshold": "25000",
            "amc_lead_days": 10,
            "depreciation_rates": {"electronics": "25", "furniture": None},
        },
    ).json()
    assert out["capitalisation_threshold"] == inr("25000.00") and out["amc_lead_days"] == 10
    assert Decimal(out["depreciation_rates"]["electronics"]) == Decimal("25")
    for bad in (
        {"capitalisation_threshold": "0"},
        {"capitalisation_threshold": "x"},
        {"amc_lead_days": -1},
        {"depreciation_rates": {"property": "5"}},
        {"depreciation_rates": {"boat": "5"}},
        {"depreciation_rates": {"other": "100"}},
        {"extra": 1},
    ):
        assert api.patch("/asset-settings", bad).status_code == 422
    ids = api.patch("/asset-settings", {"durable_category_ids": [str(uuid.uuid4())]}).json()[
        "durable_category_ids"
    ]
    assert len(ids) == 1
