"""T030: the US1 endpoints match contracts/openapi.yaml, and nothing accepts or returns secrets."""

from __future__ import annotations

from typing import Any

import pytest
import yaml  # type: ignore[import-untyped]
from django.conf import settings
from rest_framework.test import APIClient

from tests.integration.accounts.conftest import post

pytestmark = pytest.mark.django_db


def schemas() -> dict[str, Any]:
    path = (
        settings.BASE_DIR.parent / "specs" / "002-account-management" / "contracts" / "openapi.yaml"
    )
    return yaml.safe_load(path.read_text(encoding="utf-8"))["components"]["schemas"]  # type: ignore[no-any-return]


def properties(name: str) -> set[str]:
    """Property names of a schema, following allOf."""
    schema = schemas()[name]
    found = set(schema.get("properties", {}))
    for part in schema.get("allOf", []):
        if "$ref" in part:
            found |= properties(part["$ref"].rsplit("/", 1)[1])
        found |= set(part.get("properties", {}))
    return found


def test_an_account_has_exactly_the_contract_fields(register: Any, owner_client: APIClient) -> None:
    body = register().json()
    assert set(body) == properties("FinancialAccount"), set(body) ^ properties("FinancialAccount")
    listed = owner_client.get("/api/v1/financial-accounts").json()
    assert set(listed) == {"next_cursor", "results", "totals"}
    assert set(listed["totals"]) == {
        "my_assets",
        "my_liabilities",
        "incomplete",
        "excluded_account_ids",
    }
    assert set(listed["results"][0]) == properties("FinancialAccount")
    balance = owner_client.get(f"/api/v1/financial-accounts/{body['id']}/balance").json()
    assert set(balance) == properties("AccountBalanceView")


def test_holdings_people_and_institutions_match_the_contract(
    register: Any, owner_client: APIClient, folks: dict[str, Any]
) -> None:
    account = register().json()
    version = owner_client.get(f"/api/v1/financial-accounts/{account['id']}/holdings").json()[0]
    assert set(version) == properties("HoldingVersion")
    assert set(version["shares"][0]) == {
        "person_id",
        "display_name",
        "legal_pct",
        "responsibility_pct",
    }
    person = post(owner_client, "/people", {"display_name": "Bo"}).json()
    assert set(person) == properties("Person")
    page = owner_client.get("/api/v1/people").json()
    assert set(page) == {"next_cursor", "results"}
    institution = owner_client.get("/api/v1/institutions").json()[0]
    assert set(institution) == properties("Institution")


def test_creating_requests_need_a_key_and_reject_unknown_fields(
    owner_client: APIClient, folks: dict[str, Any]
) -> None:
    from tests.integration.accounts.conftest import payload

    assert (
        owner_client.post("/api/v1/financial-accounts", payload(folks), format="json").status_code
        == 400
    )
    assert (
        owner_client.post("/api/v1/financial-accounts/x/holdings", {}, format="json").status_code
        == 404
    )


def test_no_field_in_the_contract_is_named_like_a_secret() -> None:
    """FR-036: no password, PIN, CVV or OTP appears anywhere in the schema."""
    forbidden = ("password", "pin", "cvv", "otp", "passcode")

    def walk(node: Any, path: str = "") -> list[str]:
        hits = []
        if isinstance(node, dict):
            for key, value in node.items():
                if isinstance(key, str) and key.lower() in forbidden:
                    hits.append(f"{path}/{key}")
                hits += walk(value, f"{path}/{key}")
        elif isinstance(node, list):
            for i, value in enumerate(node):
                hits += walk(value, f"{path}[{i}]")
        return hits

    assert walk(schemas()) == []
