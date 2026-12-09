"""The entry list as an all-transactions view: category, view, amount range and amount sort."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.ledger.infrastructure.models import (
    Category,
    CategoryTag,
    EntryLink,
    JournalEntry,
    LedgerAccount,
)
from tests.integration.ledger_routes.test_general_ledger import post_entry

pytestmark = pytest.mark.django_db
URL = "/api/v1/entries"


def tag(entry: JournalEntry, category: Category, version: int = 1) -> None:
    line = entry.lines.get(ledger_account__type__in=["expense", "income"])
    CategoryTag.objects.create(
        line=line,
        version=version,
        category=category,
        source="owner",
        recorded_at=dt.datetime(2026, 11, 1, tzinfo=dt.UTC),
        recorded_by="test",
    )


@pytest.fixture
def books(accounts: dict[str, Any]) -> dict[str, Any]:
    hdfc, icici = accounts["hdfc"], accounts["icici"]
    expenses, income = accounts["expenses"], accounts["income"]
    food = Category.objects.create(name="Test food", kind="expense")
    rent = Category.objects.create(name="Test rent", kind="expense")
    groceries = post_entry("2026-11-03", "Groceries", [(expenses, "D", "300"), (hdfc, "C", "300")])
    flat = post_entry("2026-11-05", "Flat rent", [(expenses, "D", "9000"), (hdfc, "C", "9000")])
    post_entry("2026-11-06", "Mystery", [(expenses, "D", "50"), (icici, "C", "50")])
    post_entry("2026-11-07", "Move", [(icici, "D", "100"), (hdfc, "C", "100")], kind="transfer")
    pay = post_entry("2026-11-08", "Pay", [(hdfc, "D", "500"), (income, "C", "500")], kind="income")
    tag(groceries, food)
    tag(flat, food)
    tag(flat, rent, version=2)  # the latest tag wins
    tag(pay, food)
    return {"food": food, "rent": rent, **accounts}


def names(client: APIClient, **params: Any) -> list[str]:
    response = client.get(URL, {"page_size": 50, "order": "oldest", **params})
    assert response.status_code == 200, response.json()
    return [r["description"] for r in response.json()["results"]]


def test_a_category_filter_uses_the_latest_tag(owner_client: APIClient, books: Any) -> None:
    assert names(owner_client, category_id=books["food"].id) == ["Groceries", "Pay"]
    assert names(owner_client, category_id=books["rent"].id) == ["Flat rent"]


def test_views_pick_categorised_uncategorised_and_transfer(
    owner_client: APIClient, books: Any
) -> None:
    assert names(owner_client, view="categorised") == ["Groceries", "Flat rent", "Pay"]
    assert names(owner_client, view="uncategorised") == ["Mystery"]
    assert names(owner_client, view="transfer") == ["Move"]
    assert len(names(owner_client, view="all")) == 5
    assert owner_client.get(URL, {"view": "nonsense"}).status_code == 400


def test_the_amount_range_and_sort_use_the_entry_total(owner_client: APIClient, books: Any) -> None:
    assert names(owner_client, amount_min="300", amount_max="9000") == [
        "Groceries",
        "Flat rent",
        "Pay",
    ]
    assert names(owner_client, amount_min="1000") == ["Flat rent"]
    assert names(owner_client, amount_max="60") == ["Mystery"]
    assert names(owner_client, order="largest")[:2] == ["Flat rent", "Pay"]
    assert names(owner_client, order="smallest")[:2] == ["Mystery", "Move"]


@pytest.mark.parametrize(
    ("params", "field"),
    [
        ({"category_id": "nope"}, "category_id"),
        ({"amount_min": "lots"}, "amount_min"),
        ({"amount_max": "-5"}, "amount_max"),
        ({"amount_max": "NaN"}, "amount_max"),
    ],
)
def test_bad_filters_are_refused_in_plain_words(
    owner_client: APIClient, books: Any, params: dict[str, str], field: str
) -> None:
    response = owner_client.get(URL, params)
    assert response.status_code == 400 and field in str(response.json())


def test_filters_keep_the_member_rule_and_the_old_uncategorised_flag(
    books: Any, member: tuple[APIClient, Any]
) -> None:
    client, _ = member
    assert names(client, view="uncategorised") == ["Mystery"]  # the member's card only
    assert names(client, category_id=books["food"].id) == []
    owner_flag = client.get(URL, {"uncategorised": "true"}).json()["results"]
    assert [r["description"] for r in owner_flag] == ["Mystery"]


def test_a_filtered_page_costs_a_fixed_number_of_queries(
    owner_client: APIClient, books: Any, django_assert_max_num_queries: Any
) -> None:
    with django_assert_max_num_queries(30):
        response = owner_client.get(
            URL, {"view": "categorised", "amount_min": "1", "order": "largest", "page_size": 50}
        )
    assert response.status_code == 200 and len(response.json()["results"]) == 3


def test_the_transfers_view_includes_linked_pairs_and_moves_between_own_accounts(
    owner_client: APIClient, books: Any
) -> None:
    hdfc, icici, expenses = books["hdfc"], books["icici"], books["expenses"]
    cash = LedgerAccount.objects.create(code="CASH-WALLET", name="Test cash wallet", type="asset")
    out = post_entry("2026-11-10", "Imported out", [(expenses, "D", "70"), (hdfc, "C", "70")])
    into = post_entry("2026-11-10", "Imported in", [(icici, "D", "70"), (expenses, "C", "70")])
    EntryLink.objects.create(
        from_entry=out, to_entry=into, link_type="transfer_counterpart", created_by="t"
    )
    gone = post_entry("2026-11-11", "Unlinked later", [(expenses, "D", "5"), (hdfc, "C", "5")])
    kept = post_entry("2026-11-11", "Other side", [(icici, "D", "5"), (expenses, "C", "5")])
    link = EntryLink.objects.create(
        from_entry=gone, to_entry=kept, link_type="transfer_counterpart", created_by="t"
    )
    EntryLink.objects.create(
        from_entry=gone,
        to_entry=kept,
        link_type="transfer_counterpart",
        unlinks_link=link,
        created_by="t",
    )
    post_entry("2026-11-12", "Cash out", [(cash, "D", "200"), (hdfc, "C", "200")])
    found = names(owner_client, view="transfer")
    assert found == ["Move", "Imported out", "Imported in", "Cash out"]
    assert "Pay" not in found and "Unlinked later" not in found and "Other side" not in found


def test_an_opening_balance_and_a_huge_amount_are_not_transfers_or_errors(
    owner_client: APIClient, books: Any
) -> None:
    post_entry(
        "2026-11-13",
        "Opening",
        [(books["hdfc"], "D", "9"), (books["equity"], "C", "9")],
        kind="opening_balance",
    )
    assert "Opening" not in names(owner_client, view="transfer")
    response = owner_client.get(URL, {"amount_max": "1e999999"})
    assert response.status_code == 400 and "amount_max" in str(response.json())
