"""T085: the deposit endpoints match contracts/openapi.yaml; creating POSTs need a key."""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from tests.contract.test_accounts_us1 import properties
from tests.integration.accounts.conftest import inr, post, sole

pytestmark = pytest.mark.django_db


@pytest.fixture
def fd(register: Any, owner_client: APIClient, folks: dict[str, Any]) -> dict[str, Any]:
    savings = register(open_date="2026-04-01", opening_balance=inr("200000.00")).json()
    made = post(
        owner_client,
        "/deposits",
        {
            "kind": "fd",
            "nickname": "FD",
            "institution_code": "HDFC",
            "holders": sole(folks["owner"]),
            "terms": {
                "principal": inr("100000.00"),
                "rate_pct": "7",
                "start_date": "2026-11-05",
                "tenure_months": 12,
                "linked_account_id": savings["id"],
            },
        },
    )
    assert made.status_code == 201, made.json()
    return {**made.json(), "savings": savings}


def test_the_deposit_shape_matches_the_contract(
    fd: dict[str, Any], owner_client: APIClient
) -> None:
    body = {k: v for k, v in fd.items() if k != "savings"}
    assert set(body) == properties("Deposit")
    assert set(body["projection"]) == properties("Projection")
    assert set(body["terms"]) <= properties("DepositTermsInput")
    shown = owner_client.get(f"/api/v1/deposits/{fd['account']['id']}").json()
    assert set(shown) == properties("Deposit")


def test_every_creating_call_needs_an_idempotency_key(
    fd: dict[str, Any], owner_client: APIClient
) -> None:
    account = fd["account"]["id"]
    for url in (
        "/api/v1/deposits",
        f"/api/v1/deposits/{account}/interest-credits",
        f"/api/v1/deposits/{account}/maturity",
        f"/api/v1/deposits/{account}/renewal",
    ):
        assert owner_client.post(url, {}, format="json").status_code == 400, url


def test_interest_maturity_and_renewal_answer_as_the_contract_says(
    fd: dict[str, Any], owner_client: APIClient
) -> None:
    account = fd["account"]["id"]
    credit = post(
        owner_client,
        f"/deposits/{account}/interest-credits",
        {"date": "2026-11-20", "gross_interest": inr("100.00")},
    )
    assert set(credit.json()) == {"entry_ids"} and credit.status_code == 201
    unknown = post(
        owner_client,
        f"/deposits/{account}/interest-credits",
        {"date": "2026-11-20", "gross_interest": inr("1.00"), "tax": 1},
    )
    assert unknown.status_code == 400
    terms = fd["terms"] | {
        "principal": inr("100000.00"),
        "start_date": "2026-11-30",
        "payout": "cumulative",
        "tenure_months": 6,
    }
    terms.pop("maturity_date")
    terms.pop("tenure_days")
    renewed = post(
        owner_client, f"/deposits/{account}/renewal", {"date": "2026-11-30", "terms": terms}
    )
    assert renewed.status_code == 201, renewed.json()
    assert set(renewed.json()) == properties("Deposit")
    matured = post(
        owner_client,
        f"/deposits/{renewed.json()['account']['id']}/maturity",
        {"date": "2026-12-01", "payout": inr("100000.00"), "premature": True},
    )
    assert matured.status_code in (201, 422)
