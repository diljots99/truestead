"""F06 contract checks (T030): no trading route, no credential field, and no response that carries
a full folio, demat, PRAN or UAN number. Schemathesis fuzzing of the contract is not run here; it
needs the full stack (see docs/pending-work.md)."""

from __future__ import annotations

import json

import pytest

from tests.contract.test_schema import contract
from tests.integration.investments.conftest import *  # noqa: F403
from tests.integration.investments.test_api import call

FORBIDDEN_PATH_WORDS = ("order", "trade", "buy", "sell", "broker-login", "credentials")
FORBIDDEN_FIELDS = ("password", "api_key", "secret", "token", "pin", "otp")


def test_the_contract_has_no_order_or_trade_route():
    paths = contract("009-investment-portfolio")["paths"]
    bad = [p for p in paths if any(word in p.lower() for word in FORBIDDEN_PATH_WORDS)]
    assert bad == []


def test_no_schema_property_is_a_credential():
    schemas = contract("009-investment-portfolio")["components"]["schemas"]
    found = [
        f"{name}.{prop}"
        for name, schema in schemas.items()
        for prop in (schema.get("properties") or {})
        if prop.lower() in FORBIDDEN_FIELDS
    ]
    assert found == []


@pytest.mark.django_db
def test_no_response_carries_the_full_identifier(owner_client, make_holding):
    holding = make_holding(identifier="12345678/90", identifier_kind="folio")
    seen = ""
    for path in (
        "/investments/portfolio",
        f"/investments/holdings/{holding.id}",
        f"/investments/holdings/{holding.id}/shares",
        "/investments/allocation",
    ):
        seen += json.dumps(call(owner_client, "get", path).json())
    assert "12345678" not in seen and "12345678/90" not in seen
    assert "7/90" in seen or "/90" in seen  # the last four are the most a label may carry
