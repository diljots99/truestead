"""Property record details (025): registry and tax references, possession, owner-only reveal.

All values here are invented."""

from __future__ import annotations

import uuid
from typing import Any

import pytest

from pfm.audit.infrastructure.models import AuditRecord
from pfm.identity.application.membership import add_member
from tests.conftest import make_user
from tests.integration.assets.conftest import Api

pytestmark = pytest.mark.django_db


def make_property(api: Api, name: str = "Test Flat") -> dict[str, Any]:
    response = api.post(
        "/assets", {"category": "property", "name": name, "capitalise_mode": "warranty_only"}
    )
    assert response.status_code == 201, response.content
    out: dict[str, Any] = response.json()
    return out


def test_references_possession_and_reveal(api: Api, household: Any) -> None:
    prop = make_property(api)
    me = api.get("/people").json()["results"][0]["id"]
    p = api.put(
        f"/assets/{prop['id']}/property",
        {
            "address": "1 Test Lane",
            "registry_ref": "REG-0001-XYZ",
            "property_tax_ref": "TAX99887766",
            "possession_person_ids": [me, me],
        },
    ).json()
    assert p["registry_ref_set"] is True and p["property_tax_ref_last4"] == "7766"
    assert p["possession_person_ids"] == [me]
    assert "REG-0001" not in str(p) and "TAX9988" not in str(p)
    secret = api.get(f"/assets/{prop['id']}/property/sealed").json()
    assert api.client.get(f"/api/v1/assets/{prop['id']}/property/sealed")["Cache-Control"] == (
        "private, no-store"
    )
    assert secret == {
        "address": "1 Test Lane",
        "registry_ref": "REG-0001-XYZ",
        "property_tax_ref": "TAX99887766",
    }
    audits = AuditRecord.objects.filter(object_type="asset_property")
    assert "REG-0001" not in str([a.after for a in audits]) and audits.filter(action="reveal")
    cleared = api.put(
        f"/assets/{prop['id']}/property", {"registry_ref": " ", "property_tax_ref": None}
    ).json()
    assert cleared["registry_ref_set"] is False and cleared["property_tax_ref_last4"] is None


def test_possession_must_be_household_people(api: Api) -> None:
    prop = make_property(api)
    url = f"/assets/{prop['id']}/property"
    assert api.put(url, {"possession_person_ids": [str(uuid.uuid4())]}).status_code == 422
    assert api.put(url, {"possession_person_ids": ["nope"]}).status_code == 422
    assert api.put(url, {"possession_person_ids": "x"}).status_code == 422


def test_reveal_with_nothing_set_and_wrong_category(api: Api, make_asset: Any) -> None:
    prop = make_property(api)
    assert api.get(f"/assets/{prop['id']}/property/sealed").json() == {
        "address": None,
        "registry_ref": None,
        "property_tax_ref": None,
    }
    other = make_asset("5000.00", name="Fan")
    assert api.get(f"/assets/{other['id']}/property/sealed").status_code == 422


def test_only_the_owner_reveals_or_writes(api: Api, household: Any) -> None:
    from rest_framework.test import APIClient

    prop = make_property(api)
    api.put(f"/assets/{prop['id']}/property", {"address": "1 Test Lane"})
    user = make_user("member2@example.test")
    add_member(user, "Member Two")
    client = APIClient()
    client.force_authenticate(user)
    got = client.get(f"/api/v1/assets/{prop['id']}/property/sealed")
    assert got.status_code == 404 and "Test Lane" not in got.content.decode()
    put = client.put(f"/api/v1/assets/{prop['id']}/property", {"city": "X"}, format="json")
    assert put.status_code == 404


def test_read_property_details(api: Api, make_asset: Any) -> None:
    prop = make_property(api)
    blank = api.get(f"/assets/{prop['id']}/property").json()
    assert blank["property_type"] == "other" and blank["possession_person_ids"] == []
    api.put(f"/assets/{prop['id']}/property", {"city": "Testville", "property_tax_ref": "AB12CD34"})
    got = api.get(f"/assets/{prop['id']}/property").json()
    assert got["city"] == "Testville" and got["property_tax_ref_last4"] == "CD34"
    assert api.get(f"/assets/{make_asset('5000.00', name='Fan')['id']}/property").status_code == 422
