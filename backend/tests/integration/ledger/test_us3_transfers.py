"""T058: US3 scenarios 1 and 2, loan principal and interest (FR-019), and counterpart links."""

from __future__ import annotations

from itertools import count
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.ledger.application import queries
from pfm.ledger.infrastructure.models import Category, LedgerAccount

pytestmark = pytest.mark.django_db
_keys = count(1)


def post(client: APIClient, url: str, body: dict[str, Any]) -> Any:
    return client.post(
        f"/api/v1{url}", body, format="json", HTTP_IDEMPOTENCY_KEY=f"us3-key-{next(_keys):012d}"
    )


def inr(amount: str) -> dict[str, str]:
    return {"amount": amount, "currency": "INR"}


def fund(client: APIClient, account: LedgerAccount, equity: LedgerAccount, amount: str) -> None:
    response = post(
        client,
        "/entries",
        {
            "date": "2026-11-01",
            "description": "Opening",
            "post": True,
            "lines": [
                {"account_id": str(account.id), "side": "D", "amount": inr(amount)},
                {"account_id": str(equity.id), "side": "C", "amount": inr(amount)},
            ],
        },
    )
    assert response.status_code == 201, response.json()


def balance(account: LedgerAccount) -> str:
    return queries.account_balance(account).as_string()


def test_scenario_1_card_bill_payment_moves_balances_not_income_or_expense(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    fund(owner_client, accounts["hdfc"], accounts["equity"], "50000.00")
    spend = post(
        owner_client,
        "/transactions",
        {
            "kind": "expense",
            "date": "2026-11-02",
            "description": "Shopping",
            "amount": inr("12000.00"),
            "from_account_id": str(accounts["icici"].id),
        },
    )
    assert spend.status_code == 201
    expense_before = balance(accounts["expenses"])
    income_before = balance(accounts["income"])
    response = post(
        owner_client,
        "/transactions",
        {
            "kind": "card_payment",
            "date": "2026-11-05",
            "description": "ICICI bill",
            "amount": inr("12000.00"),
            "from_account_id": str(accounts["hdfc"].id),
            "to_account_id": str(accounts["icici"].id),
        },
    )
    assert response.status_code == 201, response.json()
    body = response.json()
    assert body["kind"] == "transfer"
    assert body["awaiting_counterpart"] is False
    assert body["plain_summary"] == "Moved ₹12,000.00 from HDFC Savings to ICICI Card"
    assert balance(accounts["hdfc"]) == "38000.00"
    assert balance(accounts["icici"]) == "0.00"
    assert balance(accounts["expenses"]) == expense_before
    assert balance(accounts["income"]) == income_before


def test_card_payment_needs_a_card_and_a_source(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    base = {
        "kind": "card_payment",
        "date": "2026-11-05",
        "description": "Bill",
        "amount": inr("100.00"),
    }
    wrong_card = post(
        owner_client,
        "/transactions",
        {
            **base,
            "from_account_id": str(accounts["hdfc"].id),
            "to_account_id": str(accounts["hdfc"].id),
        },
    )
    assert wrong_card.status_code == 422
    missing = post(
        owner_client, "/transactions", {**base, "from_account_id": str(accounts["hdfc"].id)}
    )
    assert missing.status_code == 422


def test_scenario_2_one_sided_transfer_awaits_its_counterpart(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    fund(owner_client, accounts["hdfc"], accounts["equity"], "20000.00")
    savings = LedgerAccount.objects.create(code="SBI-SAV", name="SBI Savings", type="asset")
    sent = post(
        owner_client,
        "/transactions",
        {
            "kind": "transfer",
            "date": "2026-11-10",
            "description": "To SBI",
            "amount": inr("5000.00"),
            "from_account_id": str(accounts["hdfc"].id),
        },
    )
    assert sent.status_code == 201, sent.json()
    assert sent.json()["awaiting_counterpart"] is True
    transit = LedgerAccount.objects.get(code="SYS-TRANSFER-IN-TRANSIT")
    assert balance(accounts["hdfc"]) == "15000.00"
    assert queries.account_balance(transit).as_string() != "0.00"

    received = post(
        owner_client,
        "/transactions",
        {
            "kind": "transfer",
            "date": "2026-11-11",
            "description": "From HDFC",
            "amount": inr("5000.00"),
            "to_account_id": str(savings.id),
        },
    )
    assert received.status_code == 201
    link = post(
        owner_client,
        f"/entries/{sent.json()['id']}/links",
        {"to_entry_id": received.json()["id"], "link_type": "transfer_counterpart"},
    )
    assert link.status_code == 201, link.json()
    shown = owner_client.get(f"/api/v1/entries/{sent.json()['id']}").json()
    assert shown["awaiting_counterpart"] is False
    assert any(item["link_type"] == "transfer_counterpart" for item in shown["links"])
    assert queries.account_balance(transit).as_string() == "0.00"
    assert balance(savings) == "5000.00"


def test_links_are_refused_for_mismatched_or_repeated_pairs(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    savings = LedgerAccount.objects.create(code="SBI-SAV", name="SBI Savings", type="asset")

    def one_sided(amount: str, **side: Any) -> str:
        response = post(
            owner_client,
            "/transactions",
            {
                "kind": "transfer",
                "date": "2026-11-10",
                "description": "x",
                "amount": inr(amount),
                **{k: str(v.id) for k, v in side.items()},
            },
        )
        assert response.status_code == 201, response.json()
        return str(response.json()["id"])

    sent = one_sided("5000.00", from_account_id=accounts["hdfc"])
    other_sent = one_sided("5000.00", from_account_id=accounts["icici"])
    smaller = one_sided("4000.00", to_account_id=savings)
    good = one_sided("5000.00", to_account_id=savings)
    ordinary = post(
        owner_client,
        "/transactions",
        {
            "kind": "expense",
            "date": "2026-11-10",
            "description": "plain",
            "amount": inr("5000.00"),
            "from_account_id": str(accounts["hdfc"].id),
        },
    ).json()["id"]

    def link(a: str, b: str) -> Any:
        return post(
            owner_client,
            f"/entries/{a}/links",
            {"to_entry_id": b, "link_type": "transfer_counterpart"},
        )

    assert link(sent, sent).status_code == 422  # itself
    assert link(sent, other_sent).status_code == 422  # both sent
    assert link(sent, smaller).status_code == 422  # amounts differ
    assert link(sent, ordinary).status_code == 422  # not awaiting
    assert link(sent, good).status_code == 201
    assert link(sent, good).status_code in (201, 409)  # idempotent key differs: refused as linked
    assert link(other_sent, good).status_code == 409


def test_member_records_a_transfer_to_another_household_account_and_only_the_owner_links(
    owner_client: APIClient, accounts: dict[str, Any], member: tuple[APIClient, Any]
) -> None:
    client, _ = member
    sent = post(
        client,
        "/transactions",
        {
            "kind": "transfer",
            "date": "2026-11-10",
            "description": "To the owner",
            "amount": inr("300.00"),
            "from_account_id": str(accounts["icici"].id),
        },
    )
    assert sent.status_code == 201, sent.json()
    assert sent.json()["awaiting_counterpart"] is True
    received = post(
        owner_client,
        "/transactions",
        {
            "kind": "transfer",
            "date": "2026-11-10",
            "description": "From member",
            "amount": inr("300.00"),
            "to_account_id": str(accounts["hdfc"].id),
        },
    )
    refused = post(
        client,
        f"/entries/{sent.json()['id']}/links",
        {"to_entry_id": received.json()["id"], "link_type": "transfer_counterpart"},
    )
    assert refused.status_code in (403, 404)
    done = post(
        owner_client,
        f"/entries/{sent.json()['id']}/links",
        {"to_entry_id": received.json()["id"], "link_type": "transfer_counterpart"},
    )
    assert done.status_code == 201


def test_loan_payment_keeps_principal_and_interest_on_separate_lines(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    fund(owner_client, accounts["hdfc"], accounts["equity"], "100000.00")
    loan = LedgerAccount.objects.create(code="HOME-LOAN", name="Home loan", type="liability")
    interest = Category.objects.filter(kind="expense").first()
    response = post(
        owner_client,
        "/transactions",
        {
            "kind": "loan_payment",
            "date": "2026-11-05",
            "description": "EMI",
            "amount": inr("8000.00"),
            "interest_amount": inr("2000.00"),
            "category_id": str(interest.id),
            "from_account_id": str(accounts["hdfc"].id),
            "to_account_id": str(loan.id),
        },
    )
    assert response.status_code == 201, response.json()
    lines = response.json()["lines"]
    by_label = {(ln["account_label"], ln["side"]): ln["amount"]["amount"] for ln in lines}
    assert by_label[("Home loan", "D")] == "8000.00"
    assert by_label[("Household expenses", "D")] == "2000.00"
    assert by_label[("HDFC Savings", "C")] == "10000.00"
    assert balance(accounts["hdfc"]) == "90000.00"
    assert balance(accounts["expenses"]) == "2000.00"


def test_a_kind_the_service_does_not_know_is_refused(household: Any) -> None:
    import datetime as dt

    from pfm.audit.application.services import AuditActor
    from pfm.common.money import Money
    from pfm.identity.application.membership import actor_for
    from pfm.ledger.application import transactions
    from pfm.ledger.application.posting import PostingContext

    request = transactions.TransactionRequest(
        kind="barter", date=dt.date(2026, 11, 1), description="x", amount=Money("1.00")
    )
    ctx = PostingContext(actor=AuditActor("user", str(household["owner"].pk), "api", ""))
    with pytest.raises(transactions.UnsupportedKind):
        transactions.record(request, actor_for(household["owner"].pk), ctx)
