"""T097: edge cases from the spec: zero value, extra decimals, future dates, foreign spend,
deleting what has entries, and a failure part-way leaving nothing posted."""

from __future__ import annotations

from itertools import count
from typing import Any

import pytest
from django.db import DatabaseError, connection, transaction
from rest_framework.test import APIClient

from pfm.ledger.infrastructure.models import (
    Category,
    CategoryTag,
    JournalEntry,
    JournalLine,
    LedgerAccount,
)

pytestmark = pytest.mark.django_db
_keys = count(1)


def post(client: APIClient, url: str, body: dict[str, Any]) -> Any:
    return client.post(
        f"/api/v1{url}", body, format="json", HTTP_IDEMPOTENCY_KEY=f"edge-key-{next(_keys):012d}"
    )


def inr(amount: str) -> dict[str, str]:
    return {"amount": amount, "currency": "INR"}


def expense(
    client: APIClient, accounts: dict[str, Any], amount: str, date: str = "2026-11-03", **extra: Any
) -> Any:
    return post(
        client,
        "/transactions",
        {
            "kind": "expense",
            "date": date,
            "description": "x",
            "amount": inr(amount),
            "from_account_id": str(accounts["hdfc"].id),
            **extra,
        },
    )


def test_a_zero_value_entry_is_refused(owner_client: APIClient, accounts: dict[str, Any]) -> None:
    assert expense(owner_client, accounts, "0.00").status_code == 422
    journal = post(
        owner_client,
        "/entries",
        {
            "date": "2026-11-03",
            "description": "zero",
            "post": True,
            "lines": [
                {"account_id": str(accounts["hdfc"].id), "side": "D", "amount": inr("0.00")},
                {"account_id": str(accounts["income"].id), "side": "C", "amount": inr("0.00")},
            ],
        },
    )
    assert journal.status_code == 422
    assert JournalEntry.objects.filter(state="posted").count() == 0


def test_inr_with_more_than_two_decimals_is_refused_not_rounded(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    response = expense(owner_client, accounts, "10.005")
    assert response.status_code == 422
    assert JournalEntry.objects.count() == 0


def test_a_future_dated_entry_is_refused_with_a_pointer_to_expected_entries(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    response = expense(owner_client, accounts, "10.00", date="2026-12-15")
    assert response.status_code == 422
    assert response.json()["code"] == "future_dated"
    assert "expected entry" in response.json()["detail"]
    assert JournalEntry.objects.count() == 0


def test_a_foreign_currency_spend_keeps_its_original_amount_as_reference(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    response = expense(
        owner_client,
        accounts,
        "8350.00",
        original_amount={"amount": "100.00", "currency": "USD"},
    )
    assert response.status_code == 201, response.json()
    spend = next(ln for ln in response.json()["lines"] if ln["side"] == "D")
    assert spend["amount"] == inr("8350.00")
    assert spend["original_amount"] == {"amount": "100.00", "currency": "USD"}
    from pfm.ledger.application import queries

    assert queries.account_balance(accounts["hdfc"]).as_string() == "-8350.00"  # INR only
    same = expense(owner_client, accounts, "10.00", original_amount=inr("10.00"))
    assert same.status_code == 422
    lines = post(
        owner_client,
        "/entries",
        {
            "date": "2026-11-03",
            "description": "journal with reference",
            "post": True,
            "lines": [
                {
                    "account_id": str(accounts["expenses"].id),
                    "side": "D",
                    "amount": inr("830.00"),
                    "original_amount": {"amount": "10.00", "currency": "USD"},
                },
                {"account_id": str(accounts["hdfc"].id), "side": "C", "amount": inr("830.00")},
            ],
        },
    )
    assert lines.status_code == 201, lines.json()
    assert lines.json()["lines"][0]["original_amount"]["currency"] == "USD"


def test_accounts_and_categories_with_entries_cannot_be_deleted(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    groceries = Category.objects.get(name="Groceries")
    assert (
        expense(owner_client, accounts, "10.00", category_id=str(groceries.id)).status_code == 201
    )
    assert owner_client.delete(f"/api/v1/ledger-accounts/{accounts['hdfc'].id}").status_code == 405
    assert owner_client.delete(f"/api/v1/categories/{groceries.id}").status_code == 405
    with pytest.raises(DatabaseError), transaction.atomic():
        LedgerAccount.objects.filter(id=accounts["hdfc"].id).delete()  # the database says no too
    with pytest.raises(DatabaseError), transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
            cursor.execute("DELETE FROM category WHERE id = %s", [groceries.id])
    closed = owner_client.patch(
        f"/api/v1/ledger-accounts/{accounts['hdfc'].id}", {"state": "closed"}, format="json"
    )
    assert closed.status_code == 200  # closing is the supported way
    assert (
        owner_client.patch(
            f"/api/v1/categories/{groceries.id}", {"active": False}, format="json"
        ).status_code
        == 200
    )


def test_a_failure_part_way_leaves_nothing_posted(
    owner_client: APIClient, accounts: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    groceries = Category.objects.get(name="Groceries")
    from pfm.ledger.application import categories

    def boom(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("the tag could not be written")

    monkeypatch.setattr(categories, "tag_line", boom)
    owner_client.raise_request_exception = False
    response = expense(owner_client, accounts, "10.00", category_id=str(groceries.id))
    assert response.status_code == 500
    assert JournalEntry.objects.count() == 0
    assert JournalLine.objects.count() == 0
    assert CategoryTag.objects.count() == 0
