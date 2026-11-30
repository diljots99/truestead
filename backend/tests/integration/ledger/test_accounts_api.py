"""Ledger accounts API (T035): owner-only create, visibility, rename/close/reopen, balance as of."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.audit.infrastructure.models import AuditRecord
from pfm.common.money import Money
from pfm.ledger.application import posting
from pfm.ledger.application.posting import PostingContext
from pfm.ledger.domain.entries import EntryDraft, Line, Side
from pfm.ledger.infrastructure.models import LedgerAccount, LedgerAccountParty

pytestmark = pytest.mark.django_db
URL = "/api/v1/ledger-accounts"


def create(client: APIClient, key: str = "acct-key-000000001", **body: Any) -> Any:
    data = {"code": "AXIS", "name": "Axis Savings", "type": "asset", "currency": "INR", **body}
    return client.post(URL, data, format="json", HTTP_IDEMPOTENCY_KEY=key)


@pytest.fixture
def member_client(household: Any) -> tuple[APIClient, Any]:
    from pfm.identity.application.membership import add_member
    from tests.conftest import make_user

    user = make_user("member@example.test")
    membership = add_member(user, "Member")
    client = APIClient()
    client.force_authenticate(user)
    return client, membership


def test_owner_creates_and_audit_is_written(owner_client: APIClient) -> None:
    response = create(owner_client)
    assert response.status_code == 201
    body = response.json()
    assert body["code"] == "AXIS" and body["state"] == "active" and body["is_system"] is False
    assert AuditRecord.objects.filter(action="create", object_type="ledger_account").count() == 1


def test_duplicate_code_conflicts(owner_client: APIClient) -> None:
    create(owner_client)
    assert create(owner_client, key="acct-key-000000002").status_code == 409


def test_parent_must_exist_with_same_type(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    bad = create(owner_client, parent_id=str(accounts["icici"].id))
    assert bad.status_code == 409
    good = create(owner_client, key="acct-key-000000003", parent_id=str(accounts["hdfc"].id))
    assert good.status_code == 201


def test_validation_errors_are_problem_details(owner_client: APIClient) -> None:
    response = create(owner_client, currency="inr")
    assert response.status_code == 400
    assert response["Content-Type"] == "application/problem+json"
    assert response.json()["code"] == "validation_error"


def test_list_filters_and_paginates(owner_client: APIClient, accounts: dict[str, Any]) -> None:
    body = owner_client.get(URL, {"type": "liability"}).json()
    codes = {a["code"] for a in body["results"]}
    assert "ICICI-CARD" in codes and "HDFC-SAV" not in codes
    assert owner_client.get(URL, {"state": "closed"}).json()["results"] == []


def test_get_rename_close_reopen(owner_client: APIClient, accounts: dict[str, Any]) -> None:
    url = f"{URL}/{accounts['hdfc'].id}"
    assert owner_client.get(url).json()["name"] == "HDFC Savings"
    assert (
        owner_client.patch(url, {"name": "HDFC Salary"}, format="json").json()["name"]
        == "HDFC Salary"
    )
    assert owner_client.patch(url, {"state": "closed"}, format="json").json()["state"] == "closed"
    assert owner_client.patch(url, {"state": "closed"}, format="json").status_code == 200
    assert owner_client.patch(url, {"state": "active"}, format="json").json()["state"] == "active"
    actions = list(
        AuditRecord.objects.filter(object_id=str(accounts["hdfc"].id))
        .order_by("sequence")
        .values_list("action", flat=True)
    )
    assert actions == ["update", "close", "update", "reopen"]


def test_reparent_rules(owner_client: APIClient, accounts: dict[str, Any]) -> None:
    url = f"{URL}/{accounts['hdfc'].id}"
    assert (
        owner_client.patch(url, {"parent_id": str(accounts["hdfc"].id)}, format="json").status_code
        == 409
    )
    other = LedgerAccount.objects.create(code="CASH", name="Cash", type="asset")
    assert owner_client.patch(url, {"parent_id": str(other.id)}, format="json").status_code == 200
    assert owner_client.patch(url, {"parent_id": None}, format="json").status_code == 200


def test_delete_is_not_offered(owner_client: APIClient, accounts: dict[str, Any]) -> None:
    assert owner_client.delete(f"{URL}/{accounts['hdfc'].id}").status_code == 405


def test_unknown_account_is_404(owner_client: APIClient, household: Any) -> None:
    response = owner_client.get(f"{URL}/00000000-0000-0000-0000-000000000000")
    assert response.status_code == 404
    assert response.json()["code"] == "not_visible"


def test_balance_as_of_with_entries(owner_client: APIClient, accounts: dict[str, Any]) -> None:
    ctx = PostingContext(actor=posting.AuditActor("user", "1"))
    for day, amount in ((1, "10000.00"), (3, "450.00")):
        lines = (
            Line(
                accounts["hdfc"].id, Side.DEBIT if day == 1 else Side.CREDIT, Money(amount), "INR"
            ),
            Line(
                (accounts["equity"] if day == 1 else accounts["expenses"]).id,
                Side.CREDIT if day == 1 else Side.DEBIT,
                Money(amount),
                "INR",
            ),
        )
        posting.post(EntryDraft(dt.date(2026, 11, day), "x", "journal", lines), ctx)
    url = f"{URL}/{accounts['hdfc'].id}/balance"
    body = owner_client.get(url, {"as_of": "2026-11-30"}).json()
    assert body["balance"] == {"amount": "9550.00", "currency": "INR"}
    assert body["nature"] == "owned" and len(body["entries"]["results"]) == 2
    assert owner_client.get(url, {"as_of": "2026-11-02"}).json()["balance"]["amount"] == "10000.00"
    assert owner_client.get(url).status_code == 400
    assert owner_client.get(url, {"as_of": "30/11/2026"}).status_code == 400


def test_card_balance_is_owed(owner_client: APIClient, accounts: dict[str, Any]) -> None:
    ctx = PostingContext(actor=posting.AuditActor("user", "1"))
    lines = (
        Line(accounts["equity"].id, Side.DEBIT, Money("8000"), "INR"),
        Line(accounts["icici"].id, Side.CREDIT, Money("8000"), "INR"),
    )
    posting.post(EntryDraft(dt.date(2026, 11, 1), "Opening", "opening_balance", lines), ctx)
    body = owner_client.get(f"{URL}/{accounts['icici'].id}/balance", {"as_of": "2026-11-30"}).json()
    assert body["balance"]["amount"] == "8000.00" and body["nature"] == "owed"


def test_member_sees_only_linked_accounts(member_client: Any, accounts: dict[str, Any]) -> None:
    client, membership = member_client
    assert client.get(URL).json()["results"] == []
    LedgerAccountParty.objects.create(
        ledger_account=accounts["hdfc"], person_id=membership.person_id, relation="holder"
    )
    codes = [a["code"] for a in client.get(URL).json()["results"]]
    assert codes == ["HDFC-SAV"]
    assert client.get(f"{URL}/{accounts['icici'].id}").status_code == 404


def test_member_cannot_create_or_change(member_client: Any, accounts: dict[str, Any]) -> None:
    client, membership = member_client
    LedgerAccountParty.objects.create(
        ledger_account=accounts["hdfc"], person_id=membership.person_id, relation="holder"
    )
    assert create(client).json()["code"] == "owner_only"
    response = client.patch(f"{URL}/{accounts['hdfc'].id}", {"name": "x"}, format="json")
    assert response.status_code == 403


def test_unauthenticated_and_non_members_are_refused(household: Any) -> None:
    from tests.conftest import make_user

    assert APIClient().get(URL).status_code == 403
    stranger = APIClient()
    stranger.force_authenticate(make_user("stranger@example.test"))
    assert stranger.get(URL).status_code == 403
