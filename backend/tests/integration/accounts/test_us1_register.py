"""T031: US1 scenarios 1 to 4 and the rules around them."""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.accounts.infrastructure.models import FinancialAccount
from pfm.audit.infrastructure.models import AuditRecord
from pfm.ledger.application import transactions
from pfm.ledger.infrastructure.models import JournalEntry, LedgerAccount, LedgerAccountParty
from tests.integration.accounts.conftest import inr, post, sole

pytestmark = pytest.mark.django_db


def listing(client: APIClient, **query: str) -> Any:
    response = client.get("/api/v1/financial-accounts", query)
    assert response.status_code == 200, response.json()
    return response.json()


def test_scenario_1_an_account_with_an_opening_balance_appears_with_its_entry(
    register: Any, owner_client: APIClient
) -> None:
    response = register()
    assert response.status_code == 201, response.json()
    body = response.json()
    assert body["nickname"] == "HDFC Savings" and body["last4"] == "1234"
    assert body["balance"] == inr("25000.00") and body["balance_status"] == "Inferred"
    assert body["nature"] == "owned" and body["opening_balance_known"] is True
    assert body["institution"]["name"] == "HDFC Bank" and body["has_full_number"] is False
    assert body["state"] == "open" and body["statements_expected"] is True
    entry = JournalEntry.objects.get(kind="opening_balance")
    assert entry.entry_date.isoformat() == "2026-04-01"
    assert LedgerAccount.objects.get(id=body["ledger_account_id"]).external_ref is not None
    rows = listing(owner_client)["results"]
    assert [r["nickname"] for r in rows] == ["HDFC Savings"] and rows[0]["balance"] == inr(
        "25000.00"
    )


def test_scenario_2_a_joint_account_shows_the_owners_half(
    register: Any, owner_client: APIClient, folks: dict[str, Any]
) -> None:
    holders = [
        {"person_id": str(folks["owner"]), "legal_pct": "50"},
        {"person_id": str(folks["spouse"]), "legal_pct": "50"},
    ]
    assert (
        register(nickname="Joint", opening_balance=inr("40000.00"), holders=holders).status_code
        == 201
    )
    row = listing(owner_client)["results"][0]
    assert row["balance"] == inr("40000.00") and row["my_share"] == inr("20000.00")
    assert (
        row["my_pct"] == "50"
        and row["held_by_others"] is False
        and row["basis"] == "responsibility"
    )
    detail = owner_client.get(f"/api/v1/financial-accounts/{row['id']}/balance").json()
    assert sum(float(a["amount"]["amount"]) for a in detail["allocation"]) == 40000.0
    assert {a["display_name"] for a in detail["allocation"]} == {"Owner", "Asha"}


def test_scenario_3_an_account_in_the_mothers_name_the_owner_pays_for(
    register: Any, owner_client: APIClient, folks: dict[str, Any]
) -> None:
    holders = [
        {"person_id": str(folks["mother"]), "legal_pct": "100", "responsibility_pct": "0"},
        {"person_id": str(folks["owner"]), "legal_pct": "0", "responsibility_pct": "100"},
    ]
    assert (
        register(nickname="Mother's", opening_balance=inr("10000.00"), holders=holders).status_code
        == 201
    )
    mine = listing(owner_client)["results"][0]
    assert mine["my_share"] == inr("10000.00") and mine["held_by_others"] is True
    legal = listing(owner_client, basis="legal")["results"][0]
    assert (
        legal["my_share"] == inr("0.00")
        and legal["held_by_others"] is True
        and legal["basis"] == "legal"
    )
    assert owner_client.get("/api/v1/financial-accounts", {"basis": "ownership"}).status_code == 422


def test_scenario_4_shares_that_do_not_add_to_100_are_refused_naming_the_gap(
    register: Any, folks: dict[str, Any]
) -> None:
    holders = [
        {"person_id": str(folks["owner"]), "legal_pct": "50"},
        {"person_id": str(folks["spouse"]), "legal_pct": "40"},
    ]
    refused = register(holders=holders)
    assert refused.status_code == 422
    assert refused.json()["code"] == "shares_not_100" and "missing 10%" in refused.json()["detail"]
    assert refused.json()["difference"] == "10"
    assert (
        FinancialAccount.objects.count() == 0
        and LedgerAccount.objects.filter(code__startswith="FA-").count() == 0
    )
    over = register(holders=[{"person_id": str(folks["owner"]), "legal_pct": "110"}])
    assert over.status_code == 422


def test_an_unknown_opening_balance_shows_unknown_and_is_left_out_of_totals(
    register: Any, owner_client: APIClient
) -> None:
    register(nickname="Known", opening_balance=inr("1000.00"))
    register(nickname="Mystery", opening_balance=None, institution_code="SBI", last4="5555")
    body = listing(owner_client)
    mystery = next(r for r in body["results"] if r["nickname"] == "Mystery")
    assert mystery["balance"] is None and mystery["balance_status"] == "Unknown"
    assert mystery["my_share"] is None and mystery["opening_balance_known"] is False
    assert body["totals"]["incomplete"] is True and body["totals"]["excluded_account_ids"] == [
        mystery["id"]
    ]
    assert body["totals"]["my_assets"] == inr("1000.00")
    assert (
        JournalEntry.objects.filter(kind="opening_balance").count() == 1
    )  # nothing posted for Mystery


def test_a_zero_opening_balance_is_known_and_posts_nothing(register: Any) -> None:
    body = register(opening_balance=inr("0.00")).json()
    assert body["opening_balance_known"] is True and body["balance"] == inr("0.00")
    assert JournalEntry.objects.count() == 0


def test_a_credit_card_shows_the_amount_owed_and_the_amount_owed_to_you(
    register: Any, owner_client: APIClient, folks: dict[str, Any], household: Any
) -> None:
    savings = register(nickname="Pay from", opening_balance=inr("50000.00")).json()
    card = register(
        type="credit_card",
        institution_code="ICICI",
        nickname="ICICI Card",
        last4="9999",
        opening_balance=inr("8000.00"),
        credit_limit=inr("150000.00"),
        card_network="visa",
    ).json()
    assert (
        card["nature"] == "owed"
        and card["balance"] == inr("8000.00")
        and card["credit_limit"] == inr("150000.00")
    )
    from pfm.audit.application.services import AuditActor
    from pfm.common.money import Money
    from pfm.identity.application.membership import actor_for
    from pfm.ledger.application.posting import PostingContext

    transactions.record(
        transactions.TransactionRequest(
            kind="card_payment",
            date=__import__("datetime").date(2026, 11, 5),
            description="bill",
            amount=Money("9000.00"),
            from_account_id=LedgerAccount.objects.get(id=savings["ledger_account_id"]).id,
            to_account_id=LedgerAccount.objects.get(id=card["ledger_account_id"]).id,
        ),
        actor_for(household["owner"].pk),
        PostingContext(actor=AuditActor("user", str(household["owner"].pk), "api", "")),
    )
    after = owner_client.get(f"/api/v1/financial-accounts/{card['id']}").json()
    assert after["nature"] == "owed_to_me" and after["balance"] == inr("-1000.00")
    totals = listing(owner_client)["totals"]
    assert totals["my_liabilities"] == inr("-1000.00")


def test_a_possible_duplicate_is_warned_about_not_refused(
    register: Any, owner_client: APIClient
) -> None:
    first = register().json()
    again = register(nickname="HDFC Savings 2")
    assert again.status_code == 201
    assert again.json()["warnings"] == [{"code": "possible_duplicate", "account_id": first["id"]}]
    check = post(
        owner_client,
        "/financial-accounts/duplicate-check",
        {"type": "savings", "institution_code": "HDFC", "last4": "1234"},
    )
    assert check.status_code == 200 and {r["nickname"] for r in check.json()} == {
        "HDFC Savings",
        "HDFC Savings 2",
    }
    assert check.json()[0]["last4"] == "1234"
    other = post(
        owner_client,
        "/financial-accounts/duplicate-check",
        {"type": "savings", "institution_code": "SBI", "last4": "1234"},
    )
    assert other.json() == []


def test_a_holder_change_uses_the_old_shares_for_past_dates(
    register: Any, owner_client: APIClient, folks: dict[str, Any]
) -> None:
    account = register(opening_balance=inr("40000.00")).json()
    added = post(
        owner_client,
        f"/financial-accounts/{account['id']}/holdings",
        {
            "effective_from": "2026-07-01",
            "reason": "joint holder added",
            "shares": [
                {"person_id": str(folks["owner"]), "legal_pct": "50"},
                {"person_id": str(folks["spouse"]), "legal_pct": "50"},
            ],
        },
    )
    assert added.status_code == 201, added.json()
    before = owner_client.get(
        f"/api/v1/financial-accounts/{account['id']}", {"as_of": "2026-06-30"}
    ).json()
    after = owner_client.get(
        f"/api/v1/financial-accounts/{account['id']}", {"as_of": "2026-07-01"}
    ).json()
    assert before["my_pct"] == "100" and before["my_share"] == inr("40000.00")
    assert after["my_pct"] == "50" and after["my_share"] == inr("20000.00")
    versions = owner_client.get(f"/api/v1/financial-accounts/{account['id']}/holdings").json()
    assert [v["effective_from"] for v in versions] == ["2026-07-01", "2026-04-01"]
    assert versions[0]["reason"] == "joint holder added" and len(versions[0]["shares"]) == 2


def test_holding_rules(register: Any, owner_client: APIClient, folks: dict[str, Any]) -> None:
    account = register().json()
    url = f"/financial-accounts/{account['id']}/holdings"
    shares = sole(folks["owner"])
    assert (
        post(owner_client, url, {"effective_from": "2026-04-01", "shares": shares}).status_code
        == 409
    )  # taken
    assert (
        post(owner_client, url, {"effective_from": "2026-03-01", "shares": shares}).status_code
        == 422
    )  # before opening
    assert (
        post(
            owner_client,
            url,
            {
                "effective_from": "2026-05-01",
                "shares": sole("00000000-0000-0000-0000-000000000009"),
            },
        ).status_code
        == 404
    )
    assert (
        post(
            owner_client, url, {"effective_from": "2026-05-01", "shares": shares, "pan": "x"}
        ).status_code
        == 400
    )
    assert (
        post(
            owner_client,
            url,
            {
                "effective_from": "2026-05-01",
                "shares": [{"person_id": str(folks["owner"]), "legal_pct": 100}],
            },
        ).status_code
        == 400
    )  # number, not text
    cut = owner_client.patch(f"/api/v1/people/{folks['spouse']}", {"active": False}, format="json")
    assert cut.status_code == 200  # the spouse holds nothing yet
    again = post(
        owner_client,
        url,
        {
            "effective_from": "2026-05-01",
            "shares": [{"person_id": str(folks["spouse"]), "legal_pct": "100"}],
        },
    )
    assert again.status_code == 409 and "inactive" in again.json()["detail"]


def test_party_links_follow_the_current_version_and_members_see_accounts_once_they_hold_them(
    register: Any, owner_client: APIClient, member: tuple[APIClient, Any], folks: dict[str, Any]
) -> None:
    client, membership = member
    account = register(nickname="Family").json()
    assert [r["nickname"] for r in listing(client)["results"]] == []
    assert client.get(f"/api/v1/financial-accounts/{account['id']}").status_code == 404
    holders = [
        {"person_id": str(folks["owner"]), "legal_pct": "50"},
        {"person_id": str(membership.person_id), "legal_pct": "50"},
    ]
    assert (
        post(
            owner_client,
            f"/financial-accounts/{account['id']}/holdings",
            {"effective_from": "2026-11-01", "shares": holders},
        ).status_code
        == 201
    )
    assert (
        LedgerAccountParty.objects.filter(ledger_account_id=account["ledger_account_id"]).count()
        == 2
    )
    assert [r["nickname"] for r in listing(client)["results"]] == ["Family"]
    # a future-dated version does not change who sees it today
    future = [{"person_id": str(folks["owner"]), "legal_pct": "100"}]
    post(
        owner_client,
        f"/financial-accounts/{account['id']}/holdings",
        {"effective_from": "2026-12-15", "shares": future},
    )
    assert (
        LedgerAccountParty.objects.filter(ledger_account_id=account["ledger_account_id"]).count()
        == 2
    )


def test_registration_refusals_and_defaults(register: Any, folks: dict[str, Any]) -> None:
    assert (
        register(institution_code=None).status_code == 422
    )  # a savings account needs an institution
    assert register(institution_code="NOPE").status_code == 422
    assert register(institution_code="HDFC", new_institution_name="X").status_code == 422
    assert register(nickname="  ").status_code in (400, 422)
    assert register(open_date="2027-01-01").status_code == 422
    assert register(opening_balance=inr("-5.00")).status_code == 422
    assert register(opening_balance={"amount": "5.00", "currency": "USD"}).status_code == 422
    assert register(type="credit_card").status_code == 422  # needs a credit limit
    assert register(credit_limit=inr("1.00")).status_code == 422  # a limit is for cards
    assert register(account_number="123456789012", last4="0000").status_code == 422
    assert register(account_number="12").status_code == 400
    assert (
        register(password="hunter2").status_code == 400
    )  # unknown field: no password field exists
    wallet = register(
        type="cash_wallet", institution_code=None, nickname="Wallet", opening_balance=None
    )
    assert (
        wallet.status_code == 201
        and wallet.json()["statements_expected"] is False
        and wallet.json()["institution"] is None
    )
    deposit = register(type="fixed_deposit", nickname="FD", institution_code="SBI", last4="7777")
    assert deposit.json()["statements_expected"] is False
    override = register(
        nickname="Pocket", institution_code="SBI", last4="8888", statements_expected=False
    )
    assert override.json()["statements_expected"] is False


def test_a_new_institution_is_created_once_and_reused(
    register: Any, owner_client: APIClient
) -> None:
    one = register(
        institution_code=None, new_institution_name="Local Co-op", nickname="Coop 1", last4="1111"
    ).json()
    two = register(
        institution_code=None, new_institution_name=" local co-op ", nickname="Coop 2", last4="2222"
    ).json()
    assert (
        one["institution"]["kind"] == "custom"
        and one["institution"]["custom_institution_id"]
        == two["institution"]["custom_institution_id"]
    )
    third = register(
        institution_code=None,
        custom_institution_id=one["institution"]["custom_institution_id"],
        nickname="Coop 3",
        last4="3333",
    )
    assert third.status_code == 201
    assert (
        register(
            institution_code=None,
            custom_institution_id="00000000-0000-0000-0000-000000000001",
            nickname="X",
        ).status_code
        == 422
    )
    assert (
        register(institution_code=None, new_institution_name="   ", nickname="Y").status_code == 400
    )


def test_nicknames_are_unique_and_registration_is_idempotent_and_audited(
    register: Any, owner_client: APIClient, folks: dict[str, Any]
) -> None:
    from tests.integration.accounts.conftest import payload

    assert register().status_code == 201
    assert register(nickname="hdfc savings", last4="9999").status_code == 409
    body = payload(folks, nickname="Once", last4="4444")
    key = "acc-same-key-000000001"

    def send() -> Any:
        return owner_client.post(
            "/api/v1/financial-accounts", body, format="json", HTTP_IDEMPOTENCY_KEY=key
        )

    first, second = send(), send()
    assert (
        first.json() == second.json()
        and FinancialAccount.objects.filter(nickname="Once").count() == 1
    )
    record = AuditRecord.objects.filter(action="create", object_type="financial_account").last()
    assert (
        record.after["nickname"] == "Once"
        and record.after["last4"] == "4444"
        and record.after["number_set"] is False
    )
    assert AuditRecord.objects.filter(action="holdings_change").count() == 2


def test_update_account_and_the_opening_balance_endpoint(
    register: Any, owner_client: APIClient
) -> None:
    mystery = register(nickname="Mystery", opening_balance=None, last4="5555").json()
    url = f"/api/v1/financial-accounts/{mystery['id']}"
    changed = owner_client.patch(
        url, {"nickname": "Renamed", "notes": "n", "statements_expected": False}, format="json"
    )
    assert (
        changed.status_code == 200
        and changed.json()["nickname"] == "Renamed"
        and changed.json()["notes"] == "n"
    )
    assert LedgerAccount.objects.get(id=mystery["ledger_account_id"]).name == "Renamed"
    assert owner_client.patch(url, {"nickname": ""}, format="json").status_code == 400
    assert owner_client.patch(url, {"nickname": "  "}, format="json").status_code == 400
    assert (
        owner_client.patch(url, {"type": "current"}, format="json").status_code == 400
    )  # type is fixed
    register(nickname="Other", last4="6666")
    assert owner_client.patch(url, {"nickname": "other"}, format="json").status_code == 409
    assert (
        owner_client.patch(url, {"credit_limit": inr("5.00")}, format="json").status_code == 422
    )  # not a card
    setup = post(
        owner_client,
        f"/financial-accounts/{mystery['id']}/opening-balance",
        {"amount": inr("500.00"), "date": "2026-04-01"},
    )
    assert (
        setup.status_code == 201
        and setup.json()["balance"] == inr("500.00")
        and setup.json()["opening_balance_known"] is True
    )
    assert (
        post(
            owner_client,
            f"/financial-accounts/{mystery['id']}/opening-balance",
            {"amount": inr("1.00"), "date": "2026-04-02"},
        ).status_code
        == 409
    )
    unknown = register(nickname="Still unknown", opening_balance=None, last4="7777").json()
    keep = post(
        owner_client, f"/financial-accounts/{unknown['id']}/opening-balance", {"unknown": True}
    )
    assert keep.status_code == 201 and keep.json()["balance_status"] == "Unknown"
    for bad in ({}, {"unknown": True, "amount": inr("1.00")}, {"amount": inr("1.00")}):
        assert (
            post(
                owner_client, f"/financial-accounts/{unknown['id']}/opening-balance", bad
            ).status_code
            == 400
        )
    zero = register(nickname="Zero", opening_balance=None, last4="8888").json()
    assert (
        post(
            owner_client,
            f"/financial-accounts/{zero['id']}/opening-balance",
            {"amount": inr("0.00"), "date": "2026-04-01"},
        ).json()["opening_balance_known"]
        is True
    )
    usd = register(nickname="Dollar", opening_balance=None, last4="9090", currency="USD").json()
    assert (
        post(
            owner_client,
            f"/financial-accounts/{usd['id']}/opening-balance",
            {"amount": inr("5.00"), "date": "2026-04-01"},
        ).status_code
        == 422
    )
    card = register(
        type="credit_card",
        institution_code="ICICI",
        nickname="Card",
        last4="1010",
        opening_balance=inr("1.00"),
        credit_limit=inr("100.00"),
    ).json()
    raised = owner_client.patch(
        f"/api/v1/financial-accounts/{card['id']}",
        {"credit_limit": inr("200000.00")},
        format="json",
    )
    assert raised.json()["credit_limit"] == inr("200000.00")
    assert (
        owner_client.patch(
            f"/api/v1/financial-accounts/{card['id']}",
            {"credit_limit": {"amount": "5", "currency": "USD"}},
            format="json",
        ).status_code
        == 422
    )


def test_a_member_cannot_register_or_change_accounts(
    owner_client: APIClient, member: tuple[APIClient, Any], register: Any, folks: dict[str, Any]
) -> None:
    from tests.integration.accounts.conftest import payload

    client, membership = member
    assert post(client, "/financial-accounts", payload(folks)).status_code == 403
    account = register(
        nickname="Shared", holders=[{"person_id": str(membership.person_id), "legal_pct": "100"}]
    ).json()
    assert client.get(f"/api/v1/financial-accounts/{account['id']}").status_code == 200
    assert (
        client.patch(
            f"/api/v1/financial-accounts/{account['id']}", {"notes": "x"}, format="json"
        ).status_code
        == 403
    )
    assert (
        post(
            client,
            f"/financial-accounts/{account['id']}/holdings",
            {"effective_from": "2026-05-01", "shares": sole(folks["owner"])},
        ).status_code
        == 403
    )
    assert (
        post(
            client, f"/financial-accounts/{account['id']}/opening-balance", {"unknown": True}
        ).status_code
        == 403
    )
