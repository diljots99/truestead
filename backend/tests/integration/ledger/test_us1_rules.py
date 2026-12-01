"""US1 rules and refusals: categories, drafts, filters, reports, member visibility and redaction."""

from __future__ import annotations

from itertools import count
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.audit.infrastructure.models import AuditRecord
from pfm.ledger.infrastructure.models import Category, CategoryTag

pytestmark = pytest.mark.django_db
_keys = count(1)


def key() -> str:
    return f"rules-key-{next(_keys):012d}"


def post(client: APIClient, url: str, body: dict[str, Any] | None = None) -> Any:
    return client.post(f"/api/v1{url}", body or {}, format="json", HTTP_IDEMPOTENCY_KEY=key())


def inr(amount: str) -> dict[str, str]:
    return {"amount": amount, "currency": "INR"}


def expense(client: APIClient, accounts: dict[str, Any], **extra: Any) -> Any:
    body = {
        "kind": "expense",
        "date": "2026-11-03",
        "amount": inr("450.00"),
        "from_account_id": str(accounts["hdfc"].id),
        **extra,
    }
    return post(client, "/transactions", body)


def journal(
    client: APIClient,
    accounts: dict[str, Any],
    *,
    post_now: bool = False,
    d: str = "100.00",
    c: str = "100.00",
    **line_extra: Any,
) -> Any:
    return post(
        client,
        "/entries",
        {
            "date": "2026-11-03",
            "description": "Manual",
            "post": post_now,
            "lines": [
                {
                    "account_id": str(accounts["expenses"].id),
                    "side": "D",
                    "amount": inr(d),
                    **line_extra,
                },
                {"account_id": str(accounts["hdfc"].id), "side": "C", "amount": inr(c)},
            ],
        },
    )


# ---------------------------------------------------------------- categories
def test_starter_tree_is_seeded_per_household(household: Any) -> None:
    assert Category.objects.filter(is_uncategorised=True).count() == 2
    assert Category.objects.get(name="Electricity").parent.name == "Utilities"
    assert Category.objects.get(name="Groceries").template_ref == "exp.groceries"


def test_category_list_create_rename_move_and_deactivate(
    owner_client: APIClient, household: Any
) -> None:
    listed = owner_client.get("/api/v1/categories").json()
    assert any(c["name"] == "Groceries" for c in listed)
    utilities = Category.objects.get(name="Utilities")
    created = post(
        owner_client,
        "/categories",
        {"name": "Solar", "kind": "expense", "parent_id": str(utilities.id)},
    )
    assert created.status_code == 201
    cid = created.json()["id"]
    url = f"/api/v1/categories/{cid}"
    assert (
        owner_client.patch(url, {"name": "Solar panels"}, format="json").json()["name"]
        == "Solar panels"
    )
    assert owner_client.patch(url, {"parent_id": None}, format="json").json()["parent_id"] is None
    assert owner_client.patch(url, {"active": False}, format="json").json()["active"] is False
    actions = list(
        AuditRecord.objects.filter(object_id=cid)
        .order_by("sequence")
        .values_list("action", flat=True)
    )
    assert actions == ["create", "update", "update", "deactivate"]


@pytest.mark.parametrize(
    "body",
    [
        {"name": "Groceries", "kind": "expense"},  # duplicate among siblings
        {"name": "X", "kind": "income", "parent_id": "PARENT_EXPENSE"},  # parent of another kind
        {"name": "X", "kind": "expense", "parent_id": "00000000-0000-0000-0000-000000000000"},
    ],
)
def test_category_create_refusals(
    owner_client: APIClient, household: Any, body: dict[str, Any]
) -> None:
    if body.get("parent_id") == "PARENT_EXPENSE":
        body = {**body, "parent_id": str(Category.objects.get(name="Utilities").id)}
    assert post(owner_client, "/categories", body).status_code == 409


def test_category_update_refusals(owner_client: APIClient, household: Any) -> None:
    utilities = Category.objects.get(name="Utilities")
    water = Category.objects.get(name="Water")
    uncat = Category.objects.get(kind="expense", is_uncategorised=True)
    base = "/api/v1/categories"
    assert (
        owner_client.patch(
            f"{base}/{utilities.id}", {"parent_id": str(water.id)}, format="json"
        ).status_code
        == 409
    )
    assert (
        owner_client.patch(f"{base}/{water.id}", {"name": "Gas"}, format="json").status_code == 409
    )
    assert (
        owner_client.patch(f"{base}/{uncat.id}", {"active": False}, format="json").status_code
        == 409
    )
    assert (
        owner_client.patch(
            f"{base}/00000000-0000-0000-0000-000000000000", {}, format="json"
        ).status_code
        == 404
    )


def test_members_can_list_but_not_change_categories(member: tuple[APIClient, Any]) -> None:
    client, _ = member
    assert client.get("/api/v1/categories").status_code == 200
    assert post(client, "/categories", {"name": "Mine", "kind": "expense"}).status_code == 403


def test_category_must_fit_the_line(owner_client: APIClient, accounts: dict[str, Any]) -> None:
    salary = Category.objects.get(name="Salary")
    assert (
        expense(owner_client, accounts, category_id=str(salary.id)).json()["code"]
        == "category_mismatch"
    )
    groceries = Category.objects.get(name="Groceries")
    income = post(
        owner_client,
        "/transactions",
        {
            "kind": "income",
            "date": "2026-11-03",
            "amount": inr("5"),
            "to_account_id": str(accounts["hdfc"].id),
            "category_id": str(groceries.id),
        },
    )
    assert income.json()["code"] == "category_mismatch"
    groceries.active = False
    groceries.save()
    assert (
        expense(owner_client, accounts, category_id=str(groceries.id)).json()["code"]
        == "category_mismatch"
    )
    missing = expense(owner_client, accounts, category_id="00000000-0000-0000-0000-000000000000")
    assert missing.json()["code"] == "category_mismatch"
    on_bank = journal(owner_client, accounts)
    assert on_bank.status_code == 201
    bad_line = post(
        owner_client,
        "/entries",
        {
            "date": "2026-11-03",
            "description": "x",
            "lines": [
                {
                    "account_id": str(accounts["hdfc"].id),
                    "side": "D",
                    "amount": inr("1"),
                    "category_id": str(Category.objects.get(name="Rent").id),
                },
                {"account_id": str(accounts["equity"].id), "side": "C", "amount": inr("1")},
            ],
        },
    )
    assert bad_line.json()["code"] == "category_mismatch"


# ---------------------------------------------------------------- transactions
def test_transaction_refusals(owner_client: APIClient, accounts: dict[str, Any]) -> None:
    # a transfer needs at least one account (US3 made transfers available)
    assert (
        post(
            owner_client,
            "/transactions",
            {"kind": "transfer", "date": "2026-11-03", "amount": inr("1")},
        ).json()["code"]
        == "wrong_account"
    )
    missing = post(
        owner_client, "/transactions", {"kind": "expense", "date": "2026-11-03", "amount": inr("1")}
    )
    assert missing.json()["code"] == "wrong_account"
    assert (
        expense(
            owner_client, accounts, from_account_id="00000000-0000-0000-0000-000000000000"
        ).status_code
        == 404
    )
    assert (
        expense(owner_client, accounts, from_account_id=str(accounts["income"].id)).json()["code"]
        == "wrong_account"
    )
    income_wrong = post(
        owner_client,
        "/transactions",
        {
            "kind": "income",
            "date": "2026-11-03",
            "amount": inr("1"),
            "to_account_id": str(accounts["expenses"].id),
        },
    )
    assert income_wrong.json()["code"] == "wrong_account"
    accounts["hdfc"].state = "closed"
    accounts["hdfc"].save()
    assert expense(owner_client, accounts).json()["code"] == "wrong_account"


@pytest.mark.parametrize("amount", ["0", "-5", "abc", "1.001"])
def test_bad_amounts_are_refused(
    owner_client: APIClient, accounts: dict[str, Any], amount: str
) -> None:
    assert expense(owner_client, accounts, amount=inr(amount)).status_code == 422


def test_amount_must_be_text(owner_client: APIClient, accounts: dict[str, Any]) -> None:
    response = expense(owner_client, accounts, amount={"amount": 450.5, "currency": "INR"})
    assert response.status_code == 400
    assert "as text" in str(response.json()["errors"])


def test_expense_into_a_chosen_expense_account_and_as_draft(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    from pfm.ledger.infrastructure.models import LedgerAccount

    medical = LedgerAccount.objects.create(code="MED", name="Medical", type="expense")
    entry = expense(owner_client, accounts, to_account_id=str(medical.id), post=False).json()
    assert entry["state"] == "draft" and entry["status"] is None
    assert entry["lines"][0]["account_label"] == "Medical"
    salary_acct = LedgerAccount.objects.create(code="SAL", name="Salary account", type="income")
    income = post(
        owner_client,
        "/transactions",
        {
            "kind": "income",
            "date": "2026-11-03",
            "amount": inr("10"),
            "from_account_id": str(salary_acct.id),
            "to_account_id": str(accounts["hdfc"].id),
        },
    ).json()
    assert income["lines"][1]["account_label"] == "Salary account"


# ---------------------------------------------------------------- journals and drafts
def test_journal_needs_two_lines(owner_client: APIClient, accounts: dict[str, Any]) -> None:
    one = post(
        owner_client,
        "/entries",
        {
            "date": "2026-11-03",
            "description": "x",
            "lines": [{"account_id": str(accounts["hdfc"].id), "side": "D", "amount": inr("1")}],
        },
    )
    assert one.status_code == 422


def test_journal_with_category_and_unknown_account(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    rent = Category.objects.get(name="Rent")
    entry = journal(owner_client, accounts, post_now=True, category_id=str(rent.id)).json()
    assert entry["lines"][0]["category"]["name"] == "Rent"
    assert CategoryTag.objects.get().source == "owner"
    bad = post(
        owner_client,
        "/entries",
        {
            "date": "2026-11-03",
            "description": "x",
            "lines": [
                {
                    "account_id": "00000000-0000-0000-0000-000000000000",
                    "side": "D",
                    "amount": inr("1"),
                },
                {"account_id": str(accounts["hdfc"].id), "side": "C", "amount": inr("1")},
            ],
        },
    )
    assert bad.status_code == 404


def test_posted_entries_cannot_be_edited_reposted_or_discarded(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    entry = journal(owner_client, accounts, post_now=True).json()
    url = f"/api/v1/entries/{entry['id']}"
    body = {
        "date": "2026-11-03",
        "description": "x",
        "lines": [
            {"account_id": str(accounts["expenses"].id), "side": "D", "amount": inr("1")},
            {"account_id": str(accounts["hdfc"].id), "side": "C", "amount": inr("1")},
        ],
    }
    assert owner_client.patch(url, body, format="json").status_code == 409
    assert owner_client.delete(url).status_code == 409
    assert post(owner_client, f"/entries/{entry['id']}/post").status_code == 409


def test_drafts_can_be_discarded(owner_client: APIClient, accounts: dict[str, Any]) -> None:
    draft = journal(owner_client, accounts).json()
    assert draft["state"] == "draft"
    assert owner_client.delete(f"/api/v1/entries/{draft['id']}").status_code == 204
    assert owner_client.get(f"/api/v1/entries/{draft['id']}").status_code == 404


def test_refused_post_of_a_saved_draft_keeps_it(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    draft = journal(owner_client, accounts, d="10.00", c="9.00").json()
    refused = post(owner_client, f"/entries/{draft['id']}/post")
    assert refused.status_code == 422 and refused.json()["draft_id"] == draft["id"]


def test_problems_without_a_draft_still_raise(
    owner_client: APIClient, accounts: dict[str, Any], monkeypatch: Any
) -> None:
    from pfm.common.problems import Problem
    from pfm.ledger.application import journal as journal_service

    def boom(*args: Any, **kwargs: Any) -> Any:
        raise Problem("Something else went wrong.")

    monkeypatch.setattr(journal_service, "record", boom)
    assert journal(owner_client, accounts).status_code == 422
    draft = journal_service.JournalRequest  # keep a reference so the monkeypatch is visible
    assert draft is not None
    monkeypatch.setattr(journal_service, "post_existing", boom)
    created = post(
        owner_client,
        "/transactions",
        {
            "kind": "expense",
            "date": "2026-11-03",
            "amount": inr("1"),
            "from_account_id": str(accounts["hdfc"].id),
            "post": False,
        },
    )
    assert post(owner_client, f"/entries/{created.json()['id']}/post").status_code == 422


# ---------------------------------------------------------------- listing and reports
def test_entry_list_filters(owner_client: APIClient, accounts: dict[str, Any]) -> None:
    first = expense(owner_client, accounts).json()
    journal(owner_client, accounts)
    url = "/api/v1/entries"
    assert {
        e["id"]
        for e in owner_client.get(url, {"account_id": str(accounts["hdfc"].id)}).json()["results"]
    } >= {first["id"]}
    assert owner_client.get(url, {"state": "draft"}).json()["results"][0]["state"] == "draft"
    assert owner_client.get(url, {"from": "2026-11-04"}).json()["results"] == []
    assert len(owner_client.get(url, {"to": "2026-11-03"}).json()["results"]) == 2
    assert owner_client.get(url, {"from": "bad"}).status_code == 400
    assert owner_client.get(url, {"account_id": "bad"}).status_code == 400


def test_report_parameters(owner_client: APIClient, household: Any) -> None:
    assert owner_client.get("/api/v1/reports/trial-balance").status_code == 400
    assert owner_client.get("/api/v1/reports/trial-balance", {"as_of": "x"}).status_code == 400
    bad_range = owner_client.get(
        "/api/v1/reports/category-totals", {"from": "2026-11-30", "to": "2026-11-01"}
    )
    assert bad_range.status_code == 400


def test_member_records_on_their_account_and_sees_redacted_lines(
    member: tuple[APIClient, Any], owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    client, _ = member
    mine = post(
        client,
        "/transactions",
        {
            "kind": "expense",
            "date": "2026-11-03",
            "amount": inr("80.00"),
            "from_account_id": str(accounts["icici"].id),
            "category_id": str(Category.objects.get(name="Fuel").id),
        },
    )
    assert mine.status_code == 201
    assert CategoryTag.objects.get().source == "member"
    assert expense(client, accounts).status_code == 404  # HDFC is not theirs
    owner_only = expense(owner_client, accounts).json()
    assert client.get(f"/api/v1/entries/{owner_only['id']}").status_code == 404
    assert [e["id"] for e in client.get("/api/v1/entries").json()["results"]] == [mine.json()["id"]]
    assert client.get("/api/v1/reports/trial-balance", {"as_of": "2026-11-30"}).status_code == 403
    # A card payment written by the owner shows the member only their side.
    shared = post(
        owner_client,
        "/entries",
        {
            "date": "2026-11-04",
            "description": "Card bill",
            "post": True,
            "lines": [
                {"account_id": str(accounts["icici"].id), "side": "D", "amount": inr("500.00")},
                {"account_id": str(accounts["hdfc"].id), "side": "C", "amount": inr("500.00")},
            ],
        },
    )
    seen = client.get(f"/api/v1/entries/{shared.json()['id']}").json()
    labels = [(ln["account_label"], ln["account_id"]) for ln in seen["lines"]]
    assert labels[0] == ("ICICI Card", str(accounts["icici"].id))
    assert labels[1] == ("another household account", None)
