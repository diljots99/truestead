"""T051: US2 corrections by reversal, recategorising, reclassification and audit history."""

from __future__ import annotations

from decimal import Decimal
from itertools import count
from typing import Any

import pytest
from django.db import DatabaseError, transaction
from rest_framework.test import APIClient

from pfm.audit.application.services import SYSTEM, record_audit
from pfm.common.problems import Problem
from pfm.ledger.api.corrections import EntryAuditView
from pfm.ledger.application import corrections
from pfm.ledger.application.posting import PostingContext
from pfm.ledger.infrastructure.models import (
    Category,
    CategoryTag,
    EntryLink,
    JournalEntry,
    JournalLine,
    LedgerAccount,
)

pytestmark = pytest.mark.django_db
_keys = count(1)


def post(client: APIClient, url: str, body: dict[str, Any] | None = None) -> Any:
    return client.post(
        f"/api/v1{url}", body or {}, format="json", HTTP_IDEMPOTENCY_KEY=f"us2-{next(_keys):016d}"
    )


def inr(amount: str) -> dict[str, str]:
    return {"amount": amount, "currency": "INR"}


def groceries() -> Category:
    return Category.objects.get(name="Groceries")


def spend(
    client: APIClient, account: Any, amount: str = "450.00", category: bool = True, **extra: Any
) -> dict[str, Any]:
    body = {
        "kind": "expense",
        "date": "2026-11-03",
        "amount": inr(amount),
        "from_account_id": str(account.id),
        **extra,
    }
    if category:
        body["category_id"] = str(groceries().id)
    response = post(client, "/transactions", body)
    assert response.status_code == 201, response.json()
    return response.json()  # type: ignore[no-any-return]


def entry_lines(accounts: dict[str, Any], amount: str) -> list[dict[str, Any]]:
    return [
        {"account_id": str(accounts["expenses"].id), "side": "D", "amount": inr(amount)},
        {"account_id": str(accounts["hdfc"].id), "side": "C", "amount": inr(amount)},
    ]


def balance(client: APIClient, account: Any) -> str:
    body = client.get(
        f"/api/v1/ledger-accounts/{account.id}/balance", {"as_of": "2026-11-30"}
    ).json()
    return body["balance"]["amount"]  # type: ignore[no-any-return]


def category_total(client: APIClient, name: str) -> str | None:
    rows = client.get(
        "/api/v1/reports/category-totals", {"from": "2026-11-01", "to": "2026-11-30"}
    ).json()
    return next((r["total"]["amount"] for r in rows if r["name"] == name), None)


# ---------------------------------------------------------------- scenarios
def test_scenario_1_correct_450_to_540(owner_client: APIClient, accounts: dict[str, Any]) -> None:
    original = spend(owner_client, accounts["hdfc"], description="Weekly shop")
    replacement = {
        "kind": "expense",
        "date": "2026-11-03",
        "amount": inr("540.00"),
        "from_account_id": str(accounts["hdfc"].id),
        "category_id": str(groceries().id),
    }
    response = post(
        owner_client,
        f"/entries/{original['id']}/corrections",
        {"reason": "Typed the wrong amount", "replacement": replacement},
    )
    assert response.status_code == 201
    result = response.json()
    group = result["correction_group_id"]
    assert result["original"]["correction_group_id"] == group
    assert result["reversal"]["correction_group_id"] == group
    assert result["replacement"]["correction_group_id"] == group
    assert result["reversal"]["reverses_entry_id"] == original["id"]
    assert result["reversal"]["kind"] == "reversal"
    assert result["reversal"]["plain_summary"] == "Reversal of: Weekly shop"
    assert result["reversal"]["status"] == "Derived"
    assert {"to_entry_id": original["id"], "link_type": "replaces"} in result["replacement"][
        "links"
    ]
    links = result["original"]["links"]
    assert {"to_entry_id": result["replacement"]["id"], "link_type": "replaces_by"} in links
    assert {"to_entry_id": result["reversal"]["id"], "link_type": "reversed_by"} in links
    assert result["reversal"]["links"] == [{"to_entry_id": original["id"], "link_type": "reverses"}]
    # Only ₹540.00 counts, in the account and in the category.
    assert balance(owner_client, accounts["hdfc"]) == "-540.00"
    assert category_total(owner_client, "Groceries") == "540.00"
    # The original is unchanged and still visible.
    again = owner_client.get(f"/api/v1/entries/{original['id']}").json()
    assert again["lines"] == original["lines"]
    # Audit: who and why.
    audit = owner_client.get(f"/api/v1/entries/{original['id']}/audit").json()["results"]
    correct = next(r for r in audit if r["action"] == "correct")
    assert correct["actor"] == "Owner"
    assert correct["after"]["reason"] == "Typed the wrong amount"
    assert correct["after"]["replacement_id"] == result["replacement"]["id"]


def test_scenario_2_posted_entries_cannot_be_changed_directly(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    entry = spend(owner_client, accounts["hdfc"])
    patch = owner_client.patch(
        f"/api/v1/entries/{entry['id']}",
        {"date": "2026-11-04", "description": "x", "lines": entry_lines(accounts, "540.00")},
        format="json",
    )
    assert patch.status_code == 409
    with pytest.raises(DatabaseError), transaction.atomic():
        JournalLine.objects.filter(entry_id=entry["id"]).update(amount=Decimal("1.00"))
    with pytest.raises(DatabaseError), transaction.atomic():
        JournalEntry.objects.filter(id=entry["id"]).update(entry_date="2026-11-04")


def test_scenario_3_reversal_restores_every_balance(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    before = balance(owner_client, accounts["hdfc"]), balance(owner_client, accounts["expenses"])
    entry = spend(owner_client, accounts["hdfc"], category=False)
    response = post(owner_client, f"/entries/{entry['id']}/corrections", {"reason": "Duplicate"})
    assert response.status_code == 201
    assert response.json()["replacement"] is None
    assert response.json()["reversal"]["plain_summary"] == "Reversal of an earlier entry"
    after = balance(owner_client, accounts["hdfc"]), balance(owner_client, accounts["expenses"])
    assert after == before
    assert category_total(owner_client, "Uncategorised expense") in {None, "0.00"}
    # Neither the reversed entry nor its reversal waits in the review list.
    review = owner_client.get("/api/v1/entries", {"uncategorised": "true"}).json()["results"]
    assert review == []
    audit = owner_client.get(f"/api/v1/entries/{entry['id']}/audit").json()["results"]
    assert "reverse" in {r["action"] for r in audit}


def test_scenario_4_recategorise_adds_a_tag_version(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    entry = spend(owner_client, accounts["hdfc"])
    entries_before = JournalEntry.objects.count()
    dining = Category.objects.get(name="Restaurants")
    response = post(
        owner_client,
        "/category-tags",
        {"items": [{"entry_id": entry["id"], "line_no": 1, "category_id": str(dining.id)}]},
    )
    assert response.status_code == 201
    assert response.json()["results"][0]["tag_version"] == 2
    assert JournalEntry.objects.count() == entries_before
    tags = CategoryTag.objects.filter(line__entry_id=entry["id"]).order_by("version")
    assert [t.category.name for t in tags] == ["Groceries", "Restaurants"]
    view = owner_client.get(f"/api/v1/entries/{entry['id']}").json()
    assert view["lines"][0]["category"]["name"] == "Restaurants"
    assert view["lines"] == [
        {**line, "category": view["lines"][i]["category"]} for i, line in enumerate(entry["lines"])
    ]
    audit = owner_client.get(f"/api/v1/entries/{entry['id']}/audit").json()["results"]
    tag_records = [r for r in audit if r["action"] == "tag"]
    assert [r["after"]["version"] for r in tag_records] == [1, 2]
    assert category_total(owner_client, "Restaurants") == "450.00"


# ---------------------------------------------------------------- correction refusals
def test_an_entry_is_corrected_once(owner_client: APIClient, accounts: dict[str, Any]) -> None:
    entry = spend(owner_client, accounts["hdfc"])
    assert (
        post(owner_client, f"/entries/{entry['id']}/corrections", {"reason": "x"}).status_code
        == 201
    )
    second = post(owner_client, f"/entries/{entry['id']}/corrections", {"reason": "y"})
    assert second.status_code == 409
    assert second.json()["code"] == "already_corrected"


def test_concurrent_corrections_one_wins(
    owner_client: APIClient, accounts: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The row lock serialises corrections; the unique index on reverses_entry is the backstop
    if two ever got past the check together. The loser gets 409 already_corrected."""
    entry = spend(owner_client, accounts["hdfc"])
    assert (
        post(owner_client, f"/entries/{entry['id']}/corrections", {"reason": "a"}).status_code
        == 201
    )

    def stale_check(original: JournalEntry, actor: Any) -> None:
        """As if the second request read the entry before the first committed."""

    monkeypatch.setattr(corrections, "check_correctable", stale_check)
    loser = post(owner_client, f"/entries/{entry['id']}/corrections", {"reason": "b"})
    assert loser.status_code == 409
    assert loser.json()["code"] == "already_corrected"
    assert JournalEntry.objects.filter(reverses_entry_id=entry["id"]).count() == 1


def test_reversing_a_reversal_is_refused(owner_client: APIClient, accounts: dict[str, Any]) -> None:
    entry = spend(owner_client, accounts["hdfc"])
    reversal = post(owner_client, f"/entries/{entry['id']}/corrections", {"reason": "x"}).json()[
        "reversal"
    ]
    response = post(owner_client, f"/entries/{reversal['id']}/corrections", {"reason": "undo"})
    assert response.status_code == 409
    assert "replacement" in response.json()["detail"]


def test_correcting_a_replacement_keeps_one_group(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    entry = spend(owner_client, accounts["hdfc"])
    first = post(
        owner_client,
        f"/entries/{entry['id']}/corrections",
        {
            "reason": "amount",
            "replacement": {
                "kind": "expense",
                "date": "2026-11-03",
                "amount": inr("540.00"),
                "from_account_id": str(accounts["hdfc"].id),
            },
        },
    ).json()
    second = post(
        owner_client, f"/entries/{first['replacement']['id']}/corrections", {"reason": "again"}
    ).json()
    assert second["correction_group_id"] == first["correction_group_id"]
    assert balance(owner_client, accounts["hdfc"]) == "0.00"


def test_drafts_and_blank_reasons_are_refused(
    owner_client: APIClient, accounts: dict[str, Any], household: Any
) -> None:
    draft = spend(owner_client, accounts["hdfc"], post=False)
    response = post(owner_client, f"/entries/{draft['id']}/corrections", {"reason": "x"})
    assert response.status_code == 409
    entry = spend(owner_client, accounts["hdfc"])
    assert (
        post(owner_client, f"/entries/{entry['id']}/corrections", {"reason": ""}).status_code == 400
    )
    from pfm.identity.application.membership import actor_for

    with pytest.raises(Problem, match="Say why"):
        corrections.correct(
            JournalEntry.objects.get(id=entry["id"]),
            "   ",
            None,
            actor_for(household["owner"].pk),
            PostingContext(actor=SYSTEM),
        )


def test_journal_replacement_and_a_refused_replacement_rolls_back(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    entry = spend(owner_client, accounts["hdfc"])
    lines = [
        {"account_id": str(accounts["expenses"].id), "side": "D", "amount": inr("540.00")},
        {"account_id": str(accounts["hdfc"].id), "side": "C", "amount": inr("500.00")},
    ]
    body = {"date": "2026-11-03", "description": "Fixed", "lines": lines}
    refused = post(
        owner_client, f"/entries/{entry['id']}/corrections", {"reason": "x", "replacement": body}
    )
    assert refused.status_code == 422
    assert refused.json()["code"] == "unbalanced_entry"
    assert not JournalEntry.objects.filter(reverses_entry_id=entry["id"]).exists()
    lines[1]["amount"] = inr("540.00")
    lines[0]["category_id"] = str(groceries().id)
    ok = post(
        owner_client, f"/entries/{entry['id']}/corrections", {"reason": "x", "replacement": body}
    )
    assert ok.status_code == 201
    assert ok.json()["replacement"]["kind"] == "journal"
    assert ok.json()["replacement"]["lines"][0]["category"]["name"] == "Groceries"
    bad = post(
        owner_client,
        f"/entries/{entry['id']}/corrections",
        {"reason": "x", "replacement": {"kind": "expense"}},
    )
    assert bad.status_code == 400


def test_member_corrections(
    member: tuple[APIClient, Any], owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    client, _ = member
    own = spend(client, accounts["icici"], category=False)
    assert post(client, f"/entries/{own['id']}/corrections", {"reason": "mine"}).status_code == 201
    # A card bill paid from the owner's savings: the member sees their side but can't correct it.
    bill = post(
        owner_client,
        "/entries",
        {
            "date": "2026-11-03",
            "description": "Card bill",
            "post": True,
            "lines": [
                {"account_id": str(accounts["icici"].id), "side": "D", "amount": inr("100.00")},
                {"account_id": str(accounts["hdfc"].id), "side": "C", "amount": inr("100.00")},
            ],
        },
    ).json()
    refused = post(client, f"/entries/{bill['id']}/corrections", {"reason": "no"})
    assert refused.status_code == 403
    assert refused.json()["code"] == "owner_only"


# ---------------------------------------------------------------- reclassification
def test_reclassify_an_expense_that_was_a_transfer(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    savings = LedgerAccount.objects.create(code="RD", name="Recurring deposit", type="asset")
    entry = spend(owner_client, accounts["hdfc"])
    response = post(
        owner_client,
        f"/entries/{entry['id']}/reclassifications",
        {"line_no": 1, "to_account_id": str(savings.id), "reason": "It was a deposit"},
    )
    assert response.status_code == 201
    new = response.json()
    assert new["kind"] == "reclassification"
    assert new["status"] == "Derived"
    assert [(ln["account_label"], ln["side"]) for ln in new["lines"]] == [
        ("Household expenses", "C"),
        ("Recurring deposit", "D"),
    ]
    assert EntryLink.objects.get(from_entry_id=new["id"]).link_type == "reclassifies"
    assert category_total(owner_client, "Groceries") == "0.00"
    assert balance(owner_client, savings) == "450.00"
    audit = owner_client.get(f"/api/v1/entries/{entry['id']}/audit").json()["results"]
    assert "reclassify" in {r["action"] for r in audit}
    # An untagged line reclassifies too (nothing to carry over).
    plain = spend(owner_client, accounts["hdfc"], category=False)
    again = post(
        owner_client,
        f"/entries/{plain['id']}/reclassifications",
        {"line_no": 1, "to_account_id": str(savings.id), "reason": "deposit"},
    )
    assert again.status_code == 201


def test_reclassification_refusals(
    owner_client: APIClient, accounts: dict[str, Any], household: Any
) -> None:
    entry = spend(owner_client, accounts["hdfc"])
    closed = LedgerAccount.objects.create(code="OLD", name="Old FD", type="asset", state="closed")
    usd = LedgerAccount.objects.create(code="USD", name="US account", type="asset", currency="USD")
    other_expense = LedgerAccount.objects.create(code="EXP2", name="Rent", type="expense")
    url = f"/entries/{entry['id']}/reclassifications"

    def attempt(line_no: int, account: Any) -> Any:
        return post(
            owner_client, url, {"line_no": line_no, "to_account_id": str(account), "reason": "r"}
        )

    assert attempt(1, other_expense.id).status_code == 422  # same type: a category change
    assert attempt(1, closed.id).status_code == 422
    assert attempt(1, usd.id).status_code == 422
    assert attempt(1, "00000000-0000-7000-8000-000000000000").status_code == 404
    assert attempt(9, accounts["icici"].id).status_code == 404
    draft = spend(owner_client, accounts["hdfc"], post=False)
    assert (
        post(
            owner_client,
            f"/entries/{draft['id']}/reclassifications",
            {"line_no": 1, "to_account_id": str(accounts["icici"].id), "reason": "r"},
        ).status_code
        == 409
    )
    post(owner_client, f"/entries/{entry['id']}/corrections", {"reason": "dup"})
    assert attempt(1, accounts["icici"].id).status_code == 409
    from pfm.identity.application.membership import actor_for
    from pfm.ledger.application.reclassification import reclassify

    with pytest.raises(Problem, match="Say why"):
        reclassify(
            JournalEntry.objects.get(id=entry["id"]),
            1,
            accounts["icici"].id,
            " ",
            actor_for(household["owner"].pk),
            PostingContext(actor=SYSTEM),
        )


# ---------------------------------------------------------------- audit history
def test_audit_pages_and_names(
    owner_client: APIClient, accounts: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    entry = spend(owner_client, accounts["hdfc"])
    record_audit(SYSTEM, "note", "journal_entry", entry["id"])
    from pfm.audit.application.services import AuditActor

    record_audit(AuditActor("user", "999999"), "note", "journal_entry", entry["id"])
    monkeypatch.setattr(EntryAuditView, "page_size", 2)
    first = owner_client.get(f"/api/v1/entries/{entry['id']}/audit").json()
    assert len(first["results"]) == 2 and first["next"]
    seen = list(first["results"])
    cursor = first["next"]
    while cursor:
        page = owner_client.get(f"/api/v1/entries/{entry['id']}/audit", {"cursor": cursor}).json()
        seen += page["results"]
        cursor = page["next"]
    actors = [r["actor"] for r in seen]
    assert actors[-2:] == ["System", "Former member"]
    assert [r["sequence"] for r in seen] == sorted(r["sequence"] for r in seen)
    junk = owner_client.get(f"/api/v1/entries/{entry['id']}/audit", {"cursor": "abc"}).json()
    assert junk["results"][0]["sequence"] == seen[0]["sequence"]
