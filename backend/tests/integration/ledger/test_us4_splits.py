"""T063: US4 scenarios 1 to 3 and the paisa-rounding edge case."""

from __future__ import annotations

from itertools import count
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.identity.infrastructure.models import Person
from pfm.ledger.application import queries
from pfm.ledger.infrastructure.models import Category, LedgerAccount

pytestmark = pytest.mark.django_db
_keys = count(1)


def post(client: APIClient, url: str, body: dict[str, Any]) -> Any:
    return client.post(
        f"/api/v1{url}", body, format="json", HTTP_IDEMPOTENCY_KEY=f"us4-key-{next(_keys):012d}"
    )


def inr(amount: str) -> dict[str, str]:
    return {"amount": amount, "currency": "INR"}


def split(
    client: APIClient,
    accounts: dict[str, Any],
    total: str,
    parts: list[dict[str, Any]],
    **extra: Any,
) -> Any:
    return post(
        client,
        "/transactions",
        {
            "kind": "split",
            "date": "2026-11-03",
            "description": "Supermarket",
            "amount": inr(total),
            "from_account_id": str(accounts["hdfc"].id),
            "parts": parts,
            **extra,
        },
    )


def cat(name: str) -> Category:
    return Category.objects.get(name=name)


def test_scenario_1_one_movement_and_each_category_shows_its_part(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    response = split(
        owner_client,
        accounts,
        "3200.00",
        [
            {"amount": inr("2500.00"), "category_id": str(cat("Groceries").id)},
            {"amount": inr("500.00"), "category_id": str(cat("Household items").id)},
            {"amount": inr("200.00"), "category_id": str(cat("Personal care").id)},
        ],
    )
    assert response.status_code == 201, response.json()
    body = response.json()
    assert body["kind"] == "split"
    assert body["plain_summary"] == "Paid ₹3,200.00 from HDFC Savings, split in 3 parts"
    sides = [(ln["side"], ln["amount"]["amount"]) for ln in body["lines"]]
    assert sides.count(("C", "3200.00")) == 1  # one movement on the account
    assert [ln["category"]["name"] for ln in body["lines"][:3]] == [
        "Groceries",
        "Household items",
        "Personal care",
    ]
    assert queries.account_balance(accounts["hdfc"]).as_string() == "-3200.00"
    report = owner_client.get(
        "/api/v1/reports/category-totals", {"from": "2026-11-01", "to": "2026-11-30"}
    ).json()
    by_name = {row["name"]: row["total"]["amount"] for row in report}
    assert by_name["Groceries"] == "2500.00"
    assert by_name["Household items"] == "500.00"
    assert by_name["Personal care"] == "200.00"


def test_scenario_2_parts_that_do_not_add_up_are_refused_with_the_remainder(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    short = split(
        owner_client,
        accounts,
        "3200.00",
        [{"amount": inr("2500.00")}, {"amount": inr("500.00")}],
    )
    assert short.status_code == 422
    assert short.json()["code"] == "unallocated_amount"
    assert short.json()["unallocated"] == "200.00"
    assert "₹200.00" in short.json()["detail"]
    over = split(
        owner_client, accounts, "100.00", [{"amount": inr("80.00")}, {"amount": inr("30.00")}]
    )
    assert over.status_code == 422
    assert over.json()["unallocated"] == "-10.00"
    assert "₹10.00 more than the total" in over.json()["detail"]
    assert queries.account_balance(accounts["hdfc"]).as_string() == "0.00"


def test_scenario_3_part_owed_back_is_a_receivable_not_an_expense(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    friend = Person.objects.create(display_name="Asha", kind="other")
    response = split(
        owner_client,
        accounts,
        "2000.00",
        [
            {"amount": inr("1000.00"), "category_id": str(cat("Restaurants").id)},
            {"amount": inr("1000.00"), "owed_by_person_id": str(friend.id)},
        ],
    )
    assert response.status_code == 201, response.json()
    lines = response.json()["lines"]
    assert lines[1]["account_label"] == "Receivables from persons"
    assert lines[1]["counterparty_person_id"] == str(friend.id)
    receivables = LedgerAccount.objects.get(code="SYS-RECEIVABLES")
    assert queries.account_balance(receivables).as_string() == "1000.00"
    assert queries.account_balance(accounts["expenses"]).as_string() == "1000.00"


def test_split_refusals(owner_client: APIClient, accounts: dict[str, Any]) -> None:
    friend = Person.objects.create(display_name="Asha", kind="other")
    groceries = str(cat("Groceries").id)
    salary = str(cat("Salary").id)
    parts = [{"amount": inr("50.00")}, {"amount": inr("50.00")}]
    # needs exactly one money account
    both = split(owner_client, accounts, "100.00", parts, to_account_id=str(accounts["icici"].id))
    assert both.status_code == 422
    # a single part is not a split
    assert split(owner_client, accounts, "100.00", [{"amount": inr("100.00")}]).status_code == 422
    # an owed-back part carries no category
    owed = split(
        owner_client,
        accounts,
        "100.00",
        [
            {"amount": inr("50.00"), "category_id": groceries, "owed_by_person_id": str(friend.id)},
            {"amount": inr("50.00")},
        ],
    )
    assert owed.status_code == 422
    # unknown person and wrong-kind category
    ghost = split(
        owner_client,
        accounts,
        "100.00",
        [
            {"amount": inr("50.00"), "owed_by_person_id": "00000000-0000-0000-0000-000000000009"},
            {"amount": inr("50.00")},
        ],
    )
    assert ghost.status_code == 404
    wrong = split(
        owner_client,
        accounts,
        "100.00",
        [{"amount": inr("50.00"), "category_id": salary}, {"amount": inr("50.00")}],
    )
    assert wrong.status_code == 422
    mixed = split(
        owner_client,
        accounts,
        "100.00",
        [{"amount": inr("50.00")}, {"amount": {"amount": "50.00", "currency": "USD"}}],
    )
    assert mixed.status_code == 422


def test_a_receipt_can_be_split_across_income_categories(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    response = post(
        owner_client,
        "/transactions",
        {
            "kind": "split",
            "date": "2026-11-03",
            "description": "Pay and bonus",
            "amount": inr("1000.00"),
            "to_account_id": str(accounts["hdfc"].id),
            "parts": [
                {"amount": inr("900.00"), "category_id": str(cat("Salary").id)},
                {"amount": inr("100.00")},
            ],
        },
    )
    assert response.status_code == 201, response.json()
    assert (
        response.json()["plain_summary"] == "Received ₹1,000.00 into HDFC Savings, split in 2 parts"
    )
    assert queries.account_balance(accounts["hdfc"]).as_string() == "1000.00"
    friend = Person.objects.create(display_name="Asha", kind="other")
    refused = post(
        owner_client,
        "/transactions",
        {
            "kind": "split",
            "date": "2026-11-03",
            "description": "x",
            "amount": inr("100.00"),
            "to_account_id": str(accounts["hdfc"].id),
            "parts": [
                {"amount": inr("50.00"), "owed_by_person_id": str(friend.id)},
                {"amount": inr("50.00")},
            ],
        },
    )
    assert refused.status_code == 422


def test_hundred_rupees_in_three_equal_parts_adds_up_and_flags_the_extra_paisa(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    preview = owner_client.get(
        "/api/v1/transactions/split-preview", {"amount": "100.00", "count": 3}
    )
    assert preview.status_code == 200, preview.json()
    body = preview.json()
    assert [p["amount"] for p in body["parts"]] == ["33.33", "33.33", "33.34"]
    assert body["adjusted_index"] == 2
    even = owner_client.get("/api/v1/transactions/split-preview", {"amount": "90.00", "count": 3})
    assert even.json()["adjusted_index"] is None
    assert (
        owner_client.get(
            "/api/v1/transactions/split-preview", {"amount": "1.00", "count": 1}
        ).status_code
        == 400
    )
    assert (
        owner_client.get(
            "/api/v1/transactions/split-preview", {"amount": "0.00", "count": 3}
        ).status_code
        == 422
    )
    posted = split(
        owner_client,
        accounts,
        "100.00",
        [{"amount": p} for p in [inr(x["amount"]) for x in body["parts"]]],
    )
    assert posted.status_code == 201
    assert queries.account_balance(accounts["hdfc"]).as_string() == "-100.00"


def test_member_splits_only_from_accounts_they_can_see(
    accounts: dict[str, Any], member: tuple[APIClient, Any]
) -> None:
    client, _ = member
    hidden = split(client, accounts, "100.00", [{"amount": inr("50.00")}, {"amount": inr("50.00")}])
    assert hidden.status_code == 404
    ok = post(
        client,
        "/transactions",
        {
            "kind": "split",
            "date": "2026-11-03",
            "description": "x",
            "amount": inr("100.00"),
            "from_account_id": str(accounts["icici"].id),
            "parts": [{"amount": inr("50.00")}, {"amount": inr("50.00")}],
        },
    )
    assert ok.status_code == 201, ok.json()


def test_people_list_names_active_people_for_receivable_parts(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    Person.objects.create(display_name="Asha", kind="other")
    Person.objects.create(display_name="Gone", kind="other", active=False)
    names = [
        p["display_name"]
        for p in owner_client.get("/api/v1/people", {"active": "true"}).json()["results"]
    ]
    assert names == ["Asha", "Owner"]
