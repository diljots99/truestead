"""Guard clauses and edge cases around US1: input shapes, direct service calls, repositories."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.accounts.application import accounts, holdings, registration
from pfm.accounts.infrastructure import repositories
from pfm.accounts.infrastructure.models import FinancialAccount
from pfm.audit.application.services import AuditActor
from pfm.common.money import Money
from pfm.common.problems import Problem
from pfm.identity.application.membership import actor_for
from pfm.ledger.application import accounts_port
from pfm.ledger.application.posting import PostingContext
from tests.integration.accounts.conftest import inr, post

pytestmark = pytest.mark.django_db


def audit_of(household: Any) -> AuditActor:
    return AuditActor("user", str(household["owner"].pk), "api", "")


def reg(folks: dict[str, Any], **extra: Any) -> registration.Registration:
    base: dict[str, Any] = {
        "type": "savings",
        "nickname": "Main",
        "currency": "INR",
        "open_date": dt.date(2026, 4, 1),
        "holders": [(folks["owner"], Decimal(100), None)],
        "institution_code": "HDFC",
    }
    base.update(extra)
    return registration.Registration(**base)


# ------------------------------------------------------------------ input shapes through the API
def test_money_and_percent_inputs_must_be_text_and_well_formed(
    register: Any, folks: dict[str, Any]
) -> None:
    assert (
        register(opening_balance={"amount": 5, "currency": "INR"}).status_code == 400
    )  # a number, not text
    assert (
        register(opening_balance={"amount": "5", "currency": "INR", "extra": 1}).status_code == 400
    )
    assert register(opening_balance="5.00").status_code == 400
    assert register(opening_balance={"amount": "abc", "currency": "INR"}).status_code == 400
    assert register(opening_balance={"amount": "5.005", "currency": "INR"}).status_code in (
        400,
        422,
    )
    bad = register(holders=[{"person_id": str(folks["owner"]), "legal_pct": "lots"}])
    assert bad.status_code == 400


def test_query_parameters_are_validated(register: Any, owner_client: APIClient) -> None:
    register()
    assert owner_client.get("/api/v1/financial-accounts", {"as_of": "yesterday"}).status_code == 422
    assert (
        len(owner_client.get("/api/v1/financial-accounts", {"type": "savings"}).json()["results"])
        == 1
    )
    assert (
        owner_client.get("/api/v1/financial-accounts", {"type": "current"}).json()["results"] == []
    )
    assert (
        owner_client.get("/api/v1/financial-accounts", {"state": "closed"}).json()["results"] == []
    )


def test_a_credit_limit_must_be_in_the_cards_currency_and_not_negative(register: Any) -> None:
    card = {"type": "credit_card", "institution_code": "ICICI", "nickname": "C", "last4": "1111"}
    assert register(**card, credit_limit=inr("-1.00")).status_code == 422
    assert register(**card, credit_limit={"amount": "100.00", "currency": "USD"}).status_code == 422


def test_numbers_that_are_only_separators_are_refused(
    register: Any, owner_client: APIClient
) -> None:
    account = register().json()
    assert (
        owner_client.patch(
            f"/api/v1/financial-accounts/{account['id']}", {"account_number": "----"}, format="json"
        ).status_code
        == 422
    )
    dup = post(
        owner_client,
        "/financial-accounts/duplicate-check",
        {"type": "savings", "institution_code": "HDFC", "account_number": "----"},
    )
    assert dup.status_code == 422


def test_an_account_the_owner_has_no_share_in_adds_nothing_to_their_totals(
    register: Any, owner_client: APIClient, folks: dict[str, Any]
) -> None:
    holders = [
        {"person_id": str(folks["mother"]), "legal_pct": "100", "responsibility_pct": "0"},
        {"person_id": str(folks["spouse"]), "legal_pct": "0", "responsibility_pct": "100"},
    ]
    register(nickname="Not mine", opening_balance=inr("9000.00"), holders=holders)
    body = owner_client.get("/api/v1/financial-accounts").json()
    assert body["results"][0]["my_share"] == inr("0.00") and body["totals"]["my_assets"] == inr(
        "0.00"
    )
    assert body["totals"]["incomplete"] is False


def test_a_person_who_holds_an_account_cannot_be_made_inactive(
    register: Any, owner_client: APIClient, folks: dict[str, Any]
) -> None:
    register(
        nickname="Joint",
        holders=[
            {"person_id": str(folks["owner"]), "legal_pct": "50"},
            {"person_id": str(folks["spouse"]), "legal_pct": "50"},
        ],
    )
    blocked = owner_client.patch(
        f"/api/v1/people/{folks['spouse']}", {"active": False}, format="json"
    )
    assert blocked.status_code == 409 and "Joint" in blocked.json()["detail"]
    assert (
        owner_client.patch(
            f"/api/v1/people/{folks['friend']}", {"active": False}, format="json"
        ).status_code
        == 200
    )


# ------------------------------------------------------------------ direct service calls
def test_registration_guards(household: Any, folks: dict[str, Any]) -> None:
    owner = actor_for(household["owner"].pk)
    audit = audit_of(household)
    ctx = PostingContext(actor=audit)
    with pytest.raises(Problem, match="institution's name"):
        registration.resolve_institution(
            reg(folks, institution_code=None, new_institution_name="   "), "u"
        )
    with pytest.raises(Problem, match="type of account"):
        registration.register(owner, audit, reg(folks, type="piggy_bank"), ctx)
    with pytest.raises(Problem, match="nickname"):
        registration.register(owner, audit, reg(folks, nickname="   "), ctx)
    with pytest.raises(Problem, match="last 4"):
        registration.register(owner, audit, reg(folks, last4="12"), ctx)
    assert FinancialAccount.objects.count() == 0


def test_account_updates_guard_a_blank_nickname(household: Any, folks: dict[str, Any]) -> None:
    owner = actor_for(household["owner"].pk)
    audit = audit_of(household)
    account = registration.register(owner, audit, reg(folks), PostingContext(actor=audit)).account
    with pytest.raises(Problem, match="nickname"):
        accounts.update_account(owner, audit, account, {"nickname": "  "})


def test_the_first_holders_must_start_on_the_opening_date(
    household: Any, folks: dict[str, Any]
) -> None:
    owner = actor_for(household["owner"].pk)
    audit = audit_of(household)
    backing = accounts_port.create_backing_account(
        name="Bare", type="asset", currency="INR", external_ref=uuid.uuid4()
    )
    bare = FinancialAccount.objects.create(
        type="savings",
        institution_id="HDFC",
        nickname="Bare",
        currency="INR",
        ledger_account_id=backing.id,
        open_date=dt.date(2026, 4, 1),
        created_by="t",
    )
    with pytest.raises(Problem, match="opening date"):
        holdings.add_version(
            owner, audit, bare, dt.date(2026, 5, 1), [(folks["owner"], Decimal(100), None)], None
        )


# ------------------------------------------------------------------ repositories
def test_repository_lookups(household: Any, folks: dict[str, Any]) -> None:
    owner = actor_for(household["owner"].pk)
    audit = audit_of(household)
    first = registration.register(
        owner, audit, reg(folks, last4="1234"), PostingContext(actor=audit)
    ).account
    found = repositories.accounts_by_ledger_ids([first.ledger_account_id, uuid.uuid4()])
    assert (
        list(found) == [first.ledger_account_id] and found[first.ledger_account_id].id == first.id
    )
    kwargs: dict[str, Any] = {
        "type": "savings",
        "institution_code": "HDFC",
        "custom_institution_id": None,
    }
    assert repositories.possible_duplicates(
        **kwargs, number_index=None, last4="1234", exclude_id=None
    ) == [first]
    assert (
        repositories.possible_duplicates(
            **kwargs, number_index=None, last4="1234", exclude_id=first.id
        )
        == []
    )
    assert repositories.possible_duplicates(**kwargs, number_index=None, last4=None) == []
    assert (
        repositories.possible_duplicates(
            **{**kwargs, "institution_code": None}, number_index=None, last4="1234"
        )
        == []
    )
    first.number_ciphertext, first.number_index, first.key_version = b"x", "a" * 64, 1
    first.save()
    assert repositories.possible_duplicates(**kwargs, number_index="a" * 64, last4=None) == [first]
    assert repositories.nickname_taken("main") and not repositories.nickname_taken("main", first.id)
    assert Money("1.00").currency == "INR"
