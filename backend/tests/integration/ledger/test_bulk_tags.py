"""T052: bulk recategorisation is all or nothing, audited per line, and fast (FR-017, SC-005)."""

from __future__ import annotations

import datetime as dt
import time
from itertools import count
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.audit.application.services import SYSTEM
from pfm.audit.infrastructure.models import AuditRecord
from pfm.common.money import Money
from pfm.identity.application.membership import actor_for
from pfm.ledger.application import transactions
from pfm.ledger.application.posting import PostingContext
from pfm.ledger.infrastructure.models import Category, CategoryTag, JournalEntry

pytestmark = pytest.mark.django_db
_keys = count(1)


def post(client: APIClient, url: str, body: dict[str, Any]) -> Any:
    return client.post(
        f"/api/v1{url}", body, format="json", HTTP_IDEMPOTENCY_KEY=f"bulk-{next(_keys):016d}"
    )


def make_expenses(household: Any, account: Any, n: int) -> list[JournalEntry]:
    actor = actor_for(household["owner"].pk)
    return [
        transactions.record(
            transactions.TransactionRequest(
                kind="expense",
                date=dt.date(2026, 11, 3),
                description=f"Shop {i}",
                amount=Money(f"{100 + i}.00"),
                from_account_id=account.id,
            ),
            actor,
            PostingContext(actor=SYSTEM),
        )
        for i in range(n)
    ]


def items(
    entries: list[JournalEntry], category: Category, line_no: int = 1
) -> list[dict[str, Any]]:
    return [
        {"entry_id": str(e.id), "line_no": line_no, "category_id": str(category.id)}
        for e in entries
    ]


def test_bulk_100_lines_in_one_request(
    owner_client: APIClient, household: Any, accounts: dict[str, Any]
) -> None:
    entries = make_expenses(household, accounts["hdfc"], 100)
    groceries = Category.objects.get(name="Groceries")
    audits_before = AuditRecord.objects.filter(action="tag").count()
    response = post(owner_client, "/category-tags", {"items": items(entries, groceries)})
    assert response.status_code == 201
    assert len(response.json()["results"]) == 100
    assert CategoryTag.objects.filter(category=groceries).count() == 100
    assert AuditRecord.objects.filter(action="tag").count() - audits_before == 100
    review = owner_client.get("/api/v1/entries", {"uncategorised": "true"}).json()["results"]
    assert review == []


def test_bulk_is_all_or_nothing(
    owner_client: APIClient, household: Any, accounts: dict[str, Any]
) -> None:
    entries = make_expenses(household, accounts["hdfc"], 5)
    groceries = Category.objects.get(name="Groceries")
    bad = items(entries, groceries)
    bad[3]["line_no"] = 2  # the HDFC Savings line: not an income or expense line
    response = post(owner_client, "/category-tags", {"items": bad})
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "category_mismatch"
    assert body["item"] == 4
    assert body["detail"].startswith("Line 4 of 5:") and body["detail"].endswith(
        "Nothing was changed."
    )
    assert CategoryTag.objects.count() == 0


def test_single_categorisation_is_fast(
    owner_client: APIClient, household: Any, accounts: dict[str, Any]
) -> None:
    entries = make_expenses(household, accounts["hdfc"], 1)
    groceries = Category.objects.get(name="Groceries")
    started = time.perf_counter()
    response = post(owner_client, "/category-tags", {"items": items(entries, groceries)})
    assert response.status_code == 201
    assert time.perf_counter() - started < 3.0  # SC-005


def test_bulk_limits_and_refusals(
    owner_client: APIClient, member: tuple[APIClient, Any], household: Any, accounts: dict[str, Any]
) -> None:
    groceries = Category.objects.get(name="Groceries")
    assert post(owner_client, "/category-tags", {"items": []}).status_code == 400
    too_many = [
        {
            "entry_id": "00000000-0000-7000-8000-000000000000",
            "line_no": 1,
            "category_id": str(groceries.id),
        }
    ] * 501
    assert post(owner_client, "/category-tags", {"items": too_many}).status_code == 400
    missing = post(owner_client, "/category-tags", {"items": too_many[:1]})
    assert missing.status_code == 404
    assert missing.json()["detail"] == "No such line."  # a single item gets no "Line 1 of 1"

    owners = make_expenses(household, accounts["hdfc"], 2)
    member_client, _ = member
    # Members categorise one line at a time, and only lines they can see.
    assert (
        post(member_client, "/category-tags", {"items": items(owners, groceries)}).status_code
        == 403
    )
    assert (
        post(member_client, "/category-tags", {"items": items(owners[:1], groceries)}).status_code
        == 404
    )
    own = make_expenses(household, accounts["icici"], 1)
    response = post(member_client, "/category-tags", {"items": items(own, groceries)})
    assert response.status_code == 201
    assert CategoryTag.objects.get(line__entry=own[0]).source == "member"


def test_member_cannot_tag_a_hidden_line_of_a_visible_entry(
    owner_client: APIClient, member: tuple[APIClient, Any], accounts: dict[str, Any]
) -> None:
    """A card bill paid from savings: the member sees the entry, but the savings line is hidden."""
    bill = post(
        owner_client,
        "/entries",
        {
            "date": "2026-11-03",
            "description": "Card bill",
            "post": True,
            "lines": [
                {
                    "account_id": str(accounts["icici"].id),
                    "side": "D",
                    "amount": {"amount": "100.00", "currency": "INR"},
                },
                {
                    "account_id": str(accounts["hdfc"].id),
                    "side": "C",
                    "amount": {"amount": "100.00", "currency": "INR"},
                },
            ],
        },
    ).json()
    client, _ = member
    groceries = Category.objects.get(name="Groceries")
    response = post(
        client,
        "/category-tags",
        {"items": [{"entry_id": bill["id"], "line_no": 2, "category_id": str(groceries.id)}]},
    )
    assert response.status_code == 404


def test_corrected_entries_keep_their_categories(
    owner_client: APIClient, household: Any, accounts: dict[str, Any]
) -> None:
    entries = make_expenses(household, accounts["hdfc"], 1)
    groceries = Category.objects.get(name="Groceries")
    result = post(owner_client, f"/entries/{entries[0].id}/corrections", {"reason": "dup"}).json()
    for entry_id in (entries[0].id, result["reversal"]["id"]):
        response = post(
            owner_client,
            "/category-tags",
            {
                "items": [
                    {"entry_id": str(entry_id), "line_no": 1, "category_id": str(groceries.id)}
                ]
            },
        )
        assert response.status_code == 409


def test_service_checks_the_batch_size_itself(household: Any) -> None:
    """Other callers (imports, rules) reach the service without the API's validation."""
    from pfm.common.problems import Problem
    from pfm.ledger.application.categorisation import assign

    with pytest.raises(Problem, match="between 1 and 500"):
        assign([], actor_for(household["owner"].pk), SYSTEM)
