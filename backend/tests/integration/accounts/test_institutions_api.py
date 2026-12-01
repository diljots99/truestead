"""T026: GET /institutions: shared and custom, by search and kind."""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.accounts.infrastructure import repositories
from pfm.accounts.infrastructure.models import CustomInstitution

pytestmark = pytest.mark.django_db


def get(client: APIClient, **query: str) -> Any:
    response = client.get("/api/v1/institutions", query)
    assert response.status_code == 200, response.json()
    return response.json()


def test_lists_shared_institutions_by_name_with_their_kind(owner_client: APIClient) -> None:
    rows = get(owner_client)
    assert len(rows) >= 70 and rows == sorted(rows, key=lambda r: r["name"].casefold())
    hdfc = next(r for r in rows if r["code"] == "HDFC")
    assert hdfc == {
        "code": "HDFC",
        "custom_institution_id": None,
        "name": "HDFC Bank",
        "short_name": "HDFC Bank",
        "kind": "bank",
    }


def test_search_matches_name_short_name_or_code(owner_client: APIClient) -> None:
    assert [r["code"] for r in get(owner_client, q="state bank")] == ["SBI"]
    assert "ICICI" in [r["code"] for r in get(owner_client, q="icici")]
    assert next(r["code"] for r in get(owner_client, q="sbi")) in {"SBI", "SBICARD"}
    assert get(owner_client, q="zzzz-no-such-bank") == []


def test_kind_filter_and_custom_institutions(owner_client: APIClient, household: Any) -> None:
    CustomInstitution.objects.create(name="Local Co-op Bank", created_by="t")
    wallets = get(owner_client, kind="wallet_provider")
    assert wallets and {r["kind"] for r in wallets} == {"wallet_provider"}
    custom = get(owner_client, kind="custom")
    assert [(r["name"], r["code"], r["kind"]) for r in custom] == [
        ("Local Co-op Bank", None, "custom")
    ]
    assert custom[0]["custom_institution_id"]
    everything = get(owner_client, q="co-op")
    assert [r["name"] for r in everything] == ["Local Co-op Bank"]


def test_custom_institutions_are_private_to_the_household(
    owner_client: APIClient, household: Any, other_household: Any
) -> None:
    from pfm.common.tenancy import tenant_context

    with tenant_context(other_household["tenant"].id):
        CustomInstitution.objects.create(name="Their Secret Bank", created_by="t")
    assert get(owner_client, kind="custom") == []


def test_bad_kind_is_refused(owner_client: APIClient) -> None:
    assert owner_client.get("/api/v1/institutions", {"kind": "bank-ish"}).status_code == 400


def test_repository_helpers(household: Any) -> None:
    created = repositories.create_custom_institution("  My Credit Society ", "u")
    assert created.name == "My Credit Society"
    assert repositories.custom_institution_named("my credit society").id == created.id
    assert repositories.custom_institution_named("nobody") is None
    assert repositories.institution_by_code("SBI").name == "State Bank of India"
    assert repositories.institution_by_code("NOPE") is None
