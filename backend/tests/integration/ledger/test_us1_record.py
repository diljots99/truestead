"""T040: US1 acceptance scenarios 1 to 4, end to end through the API."""

from __future__ import annotations

from itertools import count
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.ledger.infrastructure.models import Category, JournalEntry

pytestmark = pytest.mark.django_db
_keys = count(1)


def key() -> str:
    return f"us1-key-{next(_keys):012d}"


def post(client: APIClient, url: str, body: dict[str, Any]) -> Any:
    return client.post(f"/api/v1{url}", body, format="json", HTTP_IDEMPOTENCY_KEY=key())


def inr(amount: str) -> dict[str, str]:
    return {"amount": amount, "currency": "INR"}


def opening(client: APIClient, accounts: dict[str, Any], amount: str = "10000.00") -> None:
    response = post(
        client,
        "/entries",
        {
            "date": "2026-11-01",
            "description": "Opening balance",
            "post": True,
            "lines": [
                {"account_id": str(accounts["hdfc"].id), "side": "D", "amount": inr(amount)},
                {"account_id": str(accounts["equity"].id), "side": "C", "amount": inr(amount)},
            ],
        },
    )
    assert response.status_code == 201, response.json()


def test_scenario_1_expense_updates_balance_category_and_trial_balance(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    opening(owner_client, accounts)
    groceries = Category.objects.get(name="Groceries")
    response = post(
        owner_client,
        "/transactions",
        {
            "kind": "expense",
            "date": "2026-11-03",
            "description": "Weekly vegetables",
            "amount": inr("450.00"),
            "from_account_id": str(accounts["hdfc"].id),
            "category_id": str(groceries.id),
        },
    )
    assert response.status_code == 201
    entry = response.json()
    assert entry["state"] == "posted" and entry["status"] == "Inferred"
    assert entry["plain_summary"] == "Paid ₹450.00 for Groceries from HDFC Savings"
    assert entry["source"]["type"] == "owner_entry"

    balance = owner_client.get(
        f"/api/v1/ledger-accounts/{accounts['hdfc'].id}/balance", {"as_of": "2026-11-30"}
    ).json()
    assert balance["balance"] == inr("9550.00")

    totals = owner_client.get(
        "/api/v1/reports/category-totals", {"from": "2026-11-01", "to": "2026-11-30"}
    ).json()
    assert {t["name"]: t["total"]["amount"] for t in totals} == {"Groceries": "450.00"}

    tb = owner_client.get("/api/v1/reports/trial-balance", {"as_of": "2026-11-30"}).json()
    assert tb["totals_by_currency"] == [
        {"currency": "INR", "debit": "10000.00", "credit": "10000.00", "net": "0.00"}
    ]


def test_scenario_1_income_is_recorded_too(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    salary = Category.objects.get(name="Salary")
    entry = post(
        owner_client,
        "/transactions",
        {
            "kind": "income",
            "date": "2026-11-01",
            "amount": inr("185000.00"),
            "to_account_id": str(accounts["hdfc"].id),
            "category_id": str(salary.id),
        },
    ).json()
    assert entry["plain_summary"] == "Received ₹1,85,000.00 into HDFC Savings for Salary"
    totals = owner_client.get(
        "/api/v1/reports/category-totals", {"from": "2026-11-01", "to": "2026-11-30"}
    ).json()
    assert totals == [
        {
            "category_id": str(salary.id),
            "name": "Salary",
            "kind": "income",
            "total": inr("185000.00"),
        }
    ]


def test_scenario_2_unbalanced_journal_is_refused_and_kept_as_draft(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    response = post(
        owner_client,
        "/entries",
        {
            "date": "2026-11-03",
            "description": "Hand-entered",
            "post": True,
            "lines": [
                {"account_id": str(accounts["expenses"].id), "side": "D", "amount": inr("1000.00")},
                {"account_id": str(accounts["hdfc"].id), "side": "C", "amount": inr("900.00")},
            ],
        },
    )
    assert response.status_code == 422
    problem = response.json()
    assert problem["code"] == "unbalanced_entry"
    assert "100.00" in problem["detail"] and "draft" in problem["detail"]
    draft = JournalEntry.objects.get(id=problem["draft_id"])
    assert draft.state == "draft"

    fixed = owner_client.patch(
        f"/api/v1/entries/{draft.id}",
        {
            "date": "2026-11-03",
            "description": "Hand-entered",
            "lines": [
                {"account_id": str(accounts["expenses"].id), "side": "D", "amount": inr("900.00")},
                {"account_id": str(accounts["hdfc"].id), "side": "C", "amount": inr("900.00")},
            ],
        },
        format="json",
    )
    assert fixed.status_code == 200
    posted = owner_client.post(f"/api/v1/entries/{draft.id}/post", HTTP_IDEMPOTENCY_KEY=key())
    assert posted.status_code == 200 and posted.json()["state"] == "posted"


def test_scenario_3_plain_view_with_lines_one_click_away(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    created = post(
        owner_client,
        "/transactions",
        {
            "kind": "expense",
            "date": "2026-11-03",
            "amount": inr("450.00"),
            "from_account_id": str(accounts["hdfc"].id),
        },
    ).json()
    entry = owner_client.get(f"/api/v1/entries/{created['id']}").json()
    assert entry["plain_summary"].startswith("Paid ₹450.00")
    sides = [(ln["account_label"], ln["side"], ln["amount"]["amount"]) for ln in entry["lines"]]
    assert sides == [("Household expenses", "D", "450.00"), ("HDFC Savings", "C", "450.00")]


def test_scenario_4_uncategorised_is_listed_and_counted(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    created = post(
        owner_client,
        "/transactions",
        {
            "kind": "expense",
            "date": "2026-11-03",
            "amount": inr("120.00"),
            "from_account_id": str(accounts["hdfc"].id),
        },
    ).json()
    assert created["plain_summary"] == "Paid ₹120.00 for Uncategorised from HDFC Savings"
    assert created["lines"][0]["category"]["name"] == "Uncategorised expense"
    review = owner_client.get("/api/v1/entries", {"uncategorised": "true"}).json()["results"]
    assert [e["id"] for e in review] == [created["id"]]
    totals = owner_client.get(
        "/api/v1/reports/category-totals", {"from": "2026-11-01", "to": "2026-11-30"}
    ).json()
    assert totals[0]["name"] == "Uncategorised expense" and totals[0]["total"] == inr("120.00")
