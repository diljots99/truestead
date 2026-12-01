"""T067: US5 scenarios 1 and 2, plus the refusals around opening balances."""

from __future__ import annotations

from itertools import count
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.ledger.application import queries
from pfm.ledger.infrastructure.models import LedgerAccount

pytestmark = pytest.mark.django_db
_keys = count(1)


def post(client: APIClient, url: str, body: dict[str, Any]) -> Any:
    return client.post(
        f"/api/v1{url}", body, format="json", HTTP_IDEMPOTENCY_KEY=f"us5-key-{next(_keys):012d}"
    )


def opening(
    client: APIClient, account: LedgerAccount, amount: str, as_of: str = "2026-04-01"
) -> Any:
    return post(
        client,
        f"/ledger-accounts/{account.id}/opening-balance",
        {"as_of": as_of, "amount": {"amount": amount, "currency": "INR"}},
    )


def test_scenario_1_asset_opening_balance_is_held_against_opening_equity(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    response = opening(owner_client, accounts["hdfc"], "25000.00")
    assert response.status_code == 201, response.json()
    assert response.json()["kind"] == "opening_balance"
    balance = owner_client.get(
        f"/api/v1/ledger-accounts/{accounts['hdfc'].id}/balance", {"as_of": "2026-04-01"}
    ).json()
    assert balance["balance"]["amount"] == "25000.00"
    assert balance["nature"] == "owned"
    before = owner_client.get(
        f"/api/v1/ledger-accounts/{accounts['hdfc'].id}/balance", {"as_of": "2026-03-31"}
    ).json()
    assert before["balance"]["amount"] == "0.00"
    assert queries.account_balance(accounts["equity"]).as_string() == "25000.00"


def test_scenario_2_card_opening_balance_is_an_amount_owed(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    assert opening(owner_client, accounts["icici"], "8000.00").status_code == 201
    balance = owner_client.get(
        f"/api/v1/ledger-accounts/{accounts['icici'].id}/balance", {"as_of": "2026-04-01"}
    ).json()
    assert balance["balance"]["amount"] == "8000.00"
    assert balance["nature"] == "owed"


def test_trial_balance_stays_at_zero_after_both_openings(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    opening(owner_client, accounts["hdfc"], "25000.00")
    opening(owner_client, accounts["icici"], "8000.00")
    report = owner_client.get("/api/v1/reports/trial-balance", {"as_of": "2026-04-30"}).json()
    inr = next(t for t in report["totals_by_currency"] if t["currency"] == "INR")
    assert inr["net"] == "0.00"
    assert inr["debit"] == inr["credit"] == "25000.00"


def test_a_second_opening_balance_is_refused(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    assert opening(owner_client, accounts["hdfc"], "100.00").status_code == 201
    again = opening(owner_client, accounts["hdfc"], "200.00")
    assert again.status_code == 409
    assert "already has an opening balance" in again.json()["detail"]


def test_opening_balances_only_for_money_accounts_and_positive_amounts(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    assert opening(owner_client, accounts["expenses"], "100.00").status_code == 422
    assert opening(owner_client, accounts["hdfc"], "0.00").status_code == 422
    usd = post(
        owner_client,
        f"/ledger-accounts/{accounts['hdfc'].id}/opening-balance",
        {"as_of": "2026-04-01", "amount": {"amount": "5.00", "currency": "USD"}},
    )
    assert usd.status_code == 422
    accounts["hdfc"].state = "closed"
    accounts["hdfc"].save()
    assert opening(owner_client, accounts["hdfc"], "100.00").status_code == 422


def test_future_dated_opening_balance_is_refused(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    assert opening(owner_client, accounts["hdfc"], "100.00", as_of="2027-01-01").status_code == 422


def test_members_cannot_set_opening_balances_and_unknown_accounts_are_hidden(
    owner_client: APIClient, accounts: dict[str, Any], member: tuple[APIClient, Any]
) -> None:
    client, _ = member
    assert opening(client, accounts["icici"], "100.00").status_code in (403, 404)
    assert (
        opening(
            owner_client,
            accounts["hdfc"].__class__(id="00000000-0000-0000-0000-000000000001"),
            "1.00",
        ).status_code
        == 404
    )
