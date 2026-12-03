"""T136: every F06 endpoint that takes an id is household-scoped (SC-009), and T137: no full
identifier appears in any response except reveal-identifier."""

from __future__ import annotations

import datetime as dt
import json
import uuid
from decimal import Decimal
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.common import tenancy
from pfm.investments.application import discrepancies, metals
from tests.integration.investments.conftest import *  # noqa: F403
from tests.integration.investments.test_api import call

D = dt.date
pytestmark = pytest.mark.django_db
IDENTIFIER = "98765432/10"


def test_another_household_reaches_nothing_by_id(
    owner_client, other_household, make_holding, buy, audit, people, actor, monkeypatch
):
    monkeypatch.setattr(
        "pfm.identity.application.auth.recently_authenticated", lambda request: True
    )
    holding = make_holding(identifier=IDENTIFIER, identifier_kind="folio")
    row = buy(holding, D(2024, 1, 2), "10", "100")
    found = discrepancies.open_if_different(audit, holding, D(2024, 2, 1), Decimal("12"), 3)
    item = metals.create_item(
        actor,
        audit,
        metal="gold",
        description="Coin",
        weight_grams=Decimal("1"),
        purity="24K",
        holders=[(people["owner"], Decimal(100), None)],
        effective_from=D(2024, 1, 1),
    )
    stranger = APIClient()
    stranger.force_authenticate(other_household["owner"])
    h = f"/investments/holdings/{holding.id}"
    cases: list[tuple[str, str, dict[str, Any] | None]] = [
        ("get", h, None),
        ("get", f"{h}/lots", None),
        ("get", f"{h}/valuation", None),
        ("get", f"{h}/shares", None),
        ("post", f"{h}/shares", {"effective_from": "2024-06-01", "shares": []}),
        ("post", f"{h}/reveal-identifier", {}),
        (
            "post",
            f"{h}/stated-values",
            {"as_of": "2024-06-01", "amount": "1", "source_kind": "statement"},
        ),
        ("post", f"/investments/transactions/{row.id}/reverse", {"reason": "x"}),
        ("post", f"/investments/reallocations/{holding.id}/apply", {}),
        ("get", "/investments/reallocations", {"holding_id": str(holding.id)}),
        ("post", f"/investments/metal-items/{item.id}/release", {"on": "2024-03-01"}),
        (
            "post",
            f"/investments/metal-items/{item.id}/pledge",
            {"loan_id": str(uuid.uuid4()), "from_date": "2024-03-01"},
        ),
        (
            "post",
            f"/investments/cash-legs/{row.id}/match",
            {"entry_id": str(uuid.uuid4()), "line_no": 1},
        ),
        ("post", f"/investments/cash-legs/{row.id}/unmatch", {}),
        (
            "post",
            f"/investments/discrepancies/{found.id}/resolve",
            {"status": "dismissed_with_reason"},
        ),
        (
            "post",
            "/investments/transactions",
            {
                "holding_id": str(holding.id),
                "type": "purchase",
                "trade_date": "2024-02-01",
                "quantity": "1",
                "price": "1",
            },
        ),
        (
            "post",
            "/investments/sips",
            {
                "holding_id": str(holding.id),
                "amount": "1",
                "day_of_month": 5,
                "start_date": "2024-01-05",
            },
        ),
    ]
    with tenancy.tenant_context(other_household["tenant"].id):
        for method, path, body in cases:
            response = call(stranger, method, path, body)
            assert response.status_code in (403, 404, 422), (method, path, response.status_code)
            assert IDENTIFIER not in response.content.decode()
        for listing in ("holdings", "transactions", "discrepancies", "cash-legs", "sips"):
            assert call(stranger, "get", f"/investments/{listing}").json()["results"] == []
        assert call(stranger, "get", "/investments/portfolio").json()["holdings"] == []


def test_no_response_carries_the_full_identifier(owner_client, make_holding, buy, make_price, fund):
    holding = make_holding(identifier=IDENTIFIER, identifier_kind="folio")
    buy(holding, D(2024, 1, 2), "10", "100")
    make_price(fund, D(2026, 11, 27), "120")
    paths = [
        "/investments/portfolio",
        "/investments/holdings",
        f"/investments/holdings/{holding.id}",
        f"/investments/holdings/{holding.id}/lots",
        f"/investments/holdings/{holding.id}/valuation",
        f"/investments/holdings/{holding.id}/shares",
        "/investments/transactions",
        "/investments/discrepancies",
        "/investments/cash-legs",
        "/investments/returns",
        "/investments/allocation",
        "/investments/retirement",
        "/investments/sips",
    ]
    for path in paths:
        response = call(owner_client, "get", path)
        assert response.status_code == 200, path
        body = response.content.decode()
        assert IDENTIFIER not in body and "98765432" not in body, path
        assert "ciphertext" not in json.dumps(response.json()), path
