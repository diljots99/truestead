"""US2: durable purchases at or above the threshold are suggested; dismiss is permanent."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

import pytest

from pfm.assets.application import settings as asset_settings
from pfm.assets.application import suggestions
from pfm.assets.infrastructure.models import AssetSuggestion
from pfm.ledger.infrastructure.models import Category
from tests.integration.assets.conftest import Api

pytestmark = pytest.mark.django_db


def electronics() -> uuid.UUID:
    return Category.objects.get(template_ref="exp.shopping.electronics").id


def test_suggested_by_category_and_merchant(api: Api, spend: Any) -> None:
    asset_settings.get_settings()  # resolves the durable categories first
    _, line = spend("45000.00", description="Random shop", category_id=electronics())
    _, by_merchant = spend("30000.00", description="UPI Croma Retail", on="2026-11-11")
    _, both = spend("22000.00", description="IKEA Pune", on="2026-11-12", category_id=electronics())
    _, small = spend("500.00", description="Croma cable", on="2026-11-13")
    _, plain = spend("50000.00", description="Rent", on="2026-11-14")
    items = api.get("/asset-suggestions").json()["items"]
    reasons = {i["line_id"]: i["reason"] for i in items}
    assert reasons == {
        str(line.id): "category",
        str(by_merchant.id): "merchant",
        str(both.id): "category_and_merchant",
    }
    assert str(small.id) not in reasons and str(plain.id) not in reasons
    assert next(i for i in items if i["line_id"] == str(by_merchant.id))["merchant"] == "Croma"


def test_accept_prefills_and_registration_marks_it_accepted(api: Api, spend: Any) -> None:
    asset_settings.get_settings()
    _, line = spend("45000.00", description="UPI CROMA", category_id=electronics())
    sid = api.get("/asset-suggestions").json()["items"][0]["id"]
    pre = api.get(f"/asset-suggestions/{sid}/prefill").json()
    assert (
        pre["name"] == "Croma"
        and pre["category"] == "electronics"
        and pre["purchases"][0]["line_id"] == str(line.id)
    )
    created = api.post(
        "/assets",
        {
            "category": "electronics",
            "name": "TV",
            "suggestion_id": sid,
            "capitalise_mode": "from_purchase",
            "lines": [{"line_id": str(line.id)}],
        },
    )
    assert created.status_code == 201
    row = AssetSuggestion.objects.get(id=sid)
    assert row.state == "accepted" and str(row.asset_id) == created.json()["id"]
    left = api.get("/asset-suggestions").json()["items"]
    assert left == []


def test_dismiss_is_permanent(api: Api, spend: Any) -> None:
    asset_settings.get_settings()
    _, line = spend("45000.00", description="Croma", category_id=electronics())
    sid = api.get("/asset-suggestions").json()["items"][0]["id"]
    assert api.post(f"/asset-suggestions/{sid}/dismiss").json()["state"] == "dismissed"
    assert api.post(f"/asset-suggestions/{sid}/dismiss").status_code == 409
    assert api.get("/asset-suggestions").json()["items"] == []
    suggestions.sweep(dt.date(2026, 11, 30))  # the nightly sweep does not bring it back
    assert api.get("/asset-suggestions").json()["items"] == []
    assert AssetSuggestion.objects.filter(line_id=line.id).count() == 1
    assert api.post(f"/asset-suggestions/{uuid.uuid4()}/dismiss").status_code == 404


def test_sweep_finds_lines_after_a_threshold_change(api: Api, spend: Any) -> None:
    asset_settings.get_settings()
    _, line = spend("8000.00", description="Croma mixer")
    assert api.get("/asset-suggestions").json()["items"] == []
    api.patch("/asset-settings", {"capitalisation_threshold": "5000"})
    assert suggestions.sweep(dt.date(2026, 11, 30)) == 1
    assert api.get("/asset-suggestions").json()["items"][0]["line_id"] == str(line.id)


def test_suggestion_goes_stale_when_capitalised_elsewhere_or_reversed(
    api: Api, spend: Any, actor: Any, audit: Any
) -> None:
    asset_settings.get_settings()
    _, a = spend("45000.00", description="Croma TV")
    _, b = spend("30000.00", description="Croma Fridge", on="2026-11-11")
    assert len(api.get("/asset-suggestions").json()["items"]) == 2
    api.post(
        "/assets",
        {
            "category": "electronics",
            "name": "TV",
            "capitalise_mode": "from_purchase",
            "lines": [{"line_id": str(a.id)}],
        },
    )
    from pfm.ledger.application import accounts_port

    accounts_port.reverse_entry(
        actor, b.entry_id, "mistake", accounts_port.derived_context(audit, "mistake")
    )
    assert api.get("/asset-suggestions").json()["items"] == []
    assert set(AssetSuggestion.objects.values_list("state", flat=True)) <= {"accepted", "stale"}


def test_merchant_list(api: Api) -> None:
    items = api.get("/durable-merchants").json()["items"]
    assert {
        "normalised_name": "CROMA",
        "display_name": "Croma",
        "suggested_category": "electronics",
    } in items
