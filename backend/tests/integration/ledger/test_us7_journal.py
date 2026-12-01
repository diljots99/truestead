"""T079: US7 scenarios 1 and 2, adjustments needing a reason, exchanges balanced per currency."""

from __future__ import annotations

from itertools import count
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.ledger.application import queries
from pfm.ledger.infrastructure.models import JournalEntry, LedgerAccount

pytestmark = pytest.mark.django_db
_keys = count(1)


def post(client: APIClient, body: dict[str, Any]) -> Any:
    return client.post(
        "/api/v1/entries", body, format="json", HTTP_IDEMPOTENCY_KEY=f"us7-key-{next(_keys):012d}"
    )


def money(amount: str, currency: str = "INR") -> dict[str, str]:
    return {"amount": amount, "currency": currency}


def line(
    account: LedgerAccount, side: str, amount: str, currency: str = "INR", **extra: Any
) -> dict[str, Any]:
    return {"account_id": str(account.id), "side": side, "amount": money(amount, currency), **extra}


def test_scenario_1_a_balanced_three_line_entry_posts_to_every_account(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    response = post(
        owner_client,
        {
            "date": "2026-11-10",
            "description": "Accrue interest",
            "post": True,
            "lines": [
                line(accounts["hdfc"], "D", "100.00"),
                line(accounts["icici"], "D", "50.00"),
                line(accounts["income"], "C", "150.00"),
            ],
        },
    )
    assert response.status_code == 201, response.json()
    assert response.json()["kind"] == "journal"
    assert queries.account_balance(accounts["hdfc"]).as_string() == "100.00"
    assert queries.account_balance(accounts["icici"]).as_string() == "-50.00"
    assert queries.account_balance(accounts["income"]).as_string() == "150.00"


def test_unbalanced_entries_are_refused_and_kept_as_a_draft(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    response = post(
        owner_client,
        {
            "date": "2026-11-10",
            "description": "Off by 10",
            "post": True,
            "lines": [
                line(accounts["hdfc"], "D", "100.00"),
                line(accounts["income"], "C", "90.00"),
            ],
        },
    )
    assert response.status_code == 422
    assert response.json()["code"] == "unbalanced_entry"
    assert JournalEntry.objects.get(id=response.json()["draft_id"]).state == "draft"


def test_scenario_2_one_line_with_both_a_debit_and_a_credit_is_refused(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    both = {"account_id": str(accounts["hdfc"].id), "debit": "100.00", "credit": "100.00"}
    response = post(
        owner_client,
        {
            "date": "2026-11-10",
            "description": "x",
            "post": True,
            "lines": [both, line(accounts["income"], "C", "100.00")],
        },
    )
    assert response.status_code == 400
    assert JournalEntry.objects.count() == 0
    stray = line(accounts["hdfc"], "D", "100.00", credit="100.00")
    again = post(
        owner_client,
        {
            "date": "2026-11-10",
            "description": "x",
            "post": True,
            "lines": [stray, line(accounts["income"], "C", "100.00")],
        },
    )
    assert again.status_code == 400
    assert "one side and one amount" in str(again.json())


def test_an_adjustment_needs_a_reason_and_keeps_it(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    body = {
        "kind": "adjustment",
        "date": "2026-11-10",
        "description": "Bank fee found later",
        "post": True,
        "lines": [line(accounts["expenses"], "D", "118.00"), line(accounts["hdfc"], "C", "118.00")],
    }
    refused = post(owner_client, body)
    assert refused.status_code == 422
    assert "needs a reason" in refused.json()["detail"]
    assert JournalEntry.objects.count() == 0
    blank = post(owner_client, {**body, "reason": "   "})
    assert blank.status_code == 422
    ok = post(owner_client, {**body, "reason": "Fee on the October statement"})
    assert ok.status_code == 201, ok.json()
    assert ok.json()["kind"] == "adjustment"
    entry = JournalEntry.objects.get(id=ok.json()["id"])
    assert entry.reason == "Fee on the October statement"
    assert queries.account_balance(accounts["hdfc"]).as_string() == "-118.00"


def test_an_unknown_kind_is_refused(owner_client: APIClient, accounts: dict[str, Any]) -> None:
    response = post(
        owner_client,
        {
            "kind": "reversal",
            "date": "2026-11-10",
            "description": "x",
            "lines": [line(accounts["hdfc"], "D", "1.00"), line(accounts["income"], "C", "1.00")],
        },
    )
    assert response.status_code == 400


def exchange_body(
    accounts: dict[str, Any], usd: LedgerAccount, fx: LedgerAccount, **overrides: Any
) -> dict[str, Any]:
    """Buy USD 100 for ₹8,350 at 83.50: each currency balances through the exchange account."""
    return {
        "kind": "exchange",
        "date": "2026-11-10",
        "description": "Bought USD",
        "post": True,
        "lines": [
            line(usd, "D", "100.00", "USD", exchange_rate="83.5"),
            line(fx, "C", "100.00", "USD", exchange_rate="83.5"),
            line(fx, "D", "8350.00", "INR", exchange_rate="83.5"),
            line(accounts["hdfc"], "C", "8350.00", "INR", exchange_rate="83.5"),
        ],
        **overrides,
    }


@pytest.fixture
def usd_account(accounts: dict[str, Any]) -> LedgerAccount:
    return LedgerAccount.objects.create(
        code="USD-WALLET", name="USD wallet", type="asset", currency="USD"
    )


def test_a_currency_exchange_balances_in_each_currency(
    owner_client: APIClient, accounts: dict[str, Any], usd_account: LedgerAccount
) -> None:
    fx = LedgerAccount.objects.get(code="SYS-FX")
    response = post(owner_client, exchange_body(accounts, usd_account, fx))
    assert response.status_code == 201, response.json()
    assert response.json()["kind"] == "exchange"
    assert queries.account_balance(usd_account).as_string() == "100.00"
    assert queries.account_balance(accounts["hdfc"]).as_string() == "-8350.00"
    report = owner_client.get("/api/v1/reports/trial-balance", {"as_of": "2026-11-30"}).json()
    nets = {t["currency"]: t["net"] for t in report["totals_by_currency"]}
    assert nets == {"INR": "0.00", "USD": "0.00"}


def test_a_currency_exchange_refuses_a_wrong_rate_or_shape(
    owner_client: APIClient, accounts: dict[str, Any], usd_account: LedgerAccount
) -> None:
    fx = LedgerAccount.objects.get(code="SYS-FX")
    body = exchange_body(accounts, usd_account, fx)
    wrong = {**body, "lines": [dict(ln, exchange_rate="90") for ln in body["lines"]]}
    refused = post(owner_client, wrong)
    assert refused.status_code == 422
    assert refused.json()["code"] == "invalid_exchange"
    assert "Check the amounts and the rate" in refused.json()["detail"]
    mixed_rates = {
        **body,
        "lines": [body["lines"][0], *[dict(ln, exchange_rate="84") for ln in body["lines"][1:]]],
    }
    assert post(owner_client, mixed_rates).status_code == 422
    no_rate = {
        **body,
        "lines": [{k: v for k, v in ln.items() if k != "exchange_rate"} for ln in body["lines"]],
    }
    assert post(owner_client, no_rate).status_code == 422
    zero = {**body, "lines": [dict(ln, exchange_rate="0") for ln in body["lines"]]}
    assert post(owner_client, zero).status_code == 422
    inr_only = post(
        owner_client,
        {
            "kind": "exchange",
            "date": "2026-11-10",
            "description": "x",
            "post": True,
            "lines": [
                line(accounts["hdfc"], "D", "5.00", exchange_rate="1"),
                line(accounts["income"], "C", "5.00", exchange_rate="1"),
            ],
        },
    )
    assert inr_only.status_code == 422
    assert "legs in INR and in one other currency" in inr_only.json()["detail"]
    assert JournalEntry.objects.count() == 0 or all(
        e.state == "draft" for e in JournalEntry.objects.all()
    )


def test_an_exchange_saved_as_a_draft_posts_later_and_a_draft_can_change_kind(
    owner_client: APIClient, accounts: dict[str, Any], usd_account: LedgerAccount
) -> None:
    fx = LedgerAccount.objects.get(code="SYS-FX")
    draft = post(owner_client, exchange_body(accounts, usd_account, fx, post=False))
    assert draft.status_code == 201, draft.json()
    posted = owner_client.post(
        f"/api/v1/entries/{draft.json()['id']}/post",
        {},
        format="json",
        HTTP_IDEMPOTENCY_KEY="us7-post-000000000001",
    )
    assert posted.status_code == 200, posted.json()
    assert posted.json()["state"] == "posted"
    plain = post(
        owner_client,
        {
            "date": "2026-11-10",
            "description": "Simple",
            "post": False,
            "lines": [line(accounts["hdfc"], "D", "5.00"), line(accounts["income"], "C", "5.00")],
        },
    )
    changed = owner_client.patch(
        f"/api/v1/entries/{plain.json()['id']}",
        {
            "kind": "adjustment",
            "reason": "Rounding",
            "date": "2026-11-10",
            "description": "Simple",
            "lines": [line(accounts["hdfc"], "D", "5.00"), line(accounts["income"], "C", "5.00")],
        },
        format="json",
    )
    assert changed.status_code == 200, changed.json()
    assert JournalEntry.objects.get(id=plain.json()["id"]).kind == "adjustment"
