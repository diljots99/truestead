"""API tests: create and read through HTTP, refusal of credential fields, tenant isolation, and
that a full identifier never appears in an ordinary response."""

from __future__ import annotations

import itertools
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.common import tenancy

_keys = itertools.count(1)
pytestmark = pytest.mark.django_db


def call(client: APIClient, method: str, url: str, body: dict[str, Any] | None = None) -> Any:
    if method == "get":
        return client.get(f"/api/v1{url}", body or {})
    return getattr(client, method)(
        f"/api/v1{url}",
        body or {},
        format="json",
        HTTP_IDEMPOTENCY_KEY=f"inv-key-{next(_keys):012d}",
    )


@pytest.fixture
def holding_body(people: dict[str, Any], fund: Any) -> dict[str, Any]:
    return {
        "kind": "mutual_fund",
        "display_name": "Sample Fund folio",
        "effective_from": "2024-01-01",
        "instrument_id": str(fund.id),
        "identifier": "12345678/90",
        "identifier_kind": "folio",
        "shares": [{"person_id": str(people["owner"]), "legal_pct": "100"}],
    }


def test_create_buy_and_read_back(owner_client, holding_body, make_price, fund):
    created = call(owner_client, "post", "/investments/holdings", holding_body)
    assert created.status_code == 201, created.content
    holding_id = created.json()["id"]
    bought = call(
        owner_client,
        "post",
        "/investments/transactions",
        {
            "holding_id": holding_id,
            "type": "purchase",
            "trade_date": "2024-01-02",
            "quantity": "10",
            "price": "100",
        },
    )
    assert bought.status_code == 201, bought.content
    make_price(fund, __import__("datetime").date(2026, 11, 27), "120")
    detail = call(owner_client, "get", f"/investments/holdings/{holding_id}")
    assert detail.status_code == 200
    assert "12345678" not in detail.content.decode()  # only the last four characters show
    listing = call(owner_client, "get", "/investments/transactions")
    assert [r["id"] for r in listing.json()["results"]] == [bought.json()["id"]]
    assert call(owner_client, "get", "/investments/portfolio").status_code == 200
    assert (
        call(owner_client, "get", "/investments/returns", {"scope": "portfolio"}).status_code == 200
    )
    assert call(owner_client, "get", "/investments/allocation").status_code == 200
    reversed_ = call(
        owner_client,
        "post",
        f"/investments/transactions/{bought.json()['id']}/reverse",
        {"reason": "entered twice"},
    )
    assert reversed_.status_code == 201, reversed_.content


def test_credential_and_order_fields_are_refused(owner_client, holding_body):
    for field in ("password", "api_key", "order_type", "pin"):
        body = {**holding_body, field: "x"}
        response = call(owner_client, "post", "/investments/holdings", body)
        assert response.status_code == 400
    assert (
        call(owner_client, "post", "/investments/transactions", {"order_type": "buy"}).status_code
        == 400
    )


def test_another_household_cannot_see_a_holding(owner_client, holding_body, other_household):
    created = call(owner_client, "post", "/investments/holdings", holding_body).json()
    other = APIClient()
    other.force_authenticate(other_household["owner"])
    with tenancy.tenant_context(other_household["tenant"].id):
        assert call(other, "get", f"/investments/holdings/{created['id']}").status_code == 404
        assert call(other, "get", "/investments/holdings").json()["results"] == []
        assert call(other, "get", "/investments/transactions").json()["results"] == []


def test_an_anonymous_caller_is_refused():
    assert APIClient().get("/api/v1/investments/portfolio").status_code in (401, 403)


def test_misc_reads(owner_client):
    for path in (
        "/investments/discrepancies",
        "/investments/cash-legs",
        "/investments/sips",
        "/investments/retirement",
        "/investments/prices/status",
        "/investments/reports/realised-gains",
        "/investments/reports/foreign-assets",
    ):
        assert call(owner_client, "get", path).status_code == 200, path
