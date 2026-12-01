"""T032: revealing a full account number (US1 scenario 5, FR-035)."""

from __future__ import annotations

import json
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.audit.infrastructure.models import AuditRecord
from tests.integration.accounts.conftest import post

pytestmark = pytest.mark.django_db
NUMBER = "123456789012"


@pytest.fixture
def reauthenticated(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "pfm.identity.application.auth.recently_authenticated", lambda request: True
    )


def reveal(client: APIClient, account_id: str) -> Any:
    return client.post(f"/api/v1/financial-accounts/{account_id}/reveal-number", {}, format="json")


@pytest.fixture
def account(register: Any) -> dict[str, Any]:
    response = register(account_number="1234-5678 9012", last4=None)
    assert response.status_code == 201, response.json()
    return response.json()  # type: ignore[no-any-return]


def test_without_a_recent_reauthentication_the_answer_is_401(
    owner_client: APIClient, account: dict[str, Any]
) -> None:
    response = reveal(owner_client, account["id"])
    assert response.status_code == 401 and response.json()["code"] == "reauthentication_required"
    assert AuditRecord.objects.filter(action="account_number.revealed").count() == 0


def test_the_owner_sees_the_number_with_no_store_and_one_audit_record(
    owner_client: APIClient, account: dict[str, Any], reauthenticated: None
) -> None:
    response = reveal(owner_client, account["id"])
    assert response.status_code == 200, response.json()
    assert response.json()["account_number"] == NUMBER and response.json()["revealed_at"]
    assert response["Cache-Control"] == "no-store"
    record = AuditRecord.objects.get(action="account_number.revealed")
    assert record.object_id == account["id"] and record.after == {"last4": "9012"}
    assert NUMBER not in json.dumps([record.before, record.after])


def test_only_a_legal_holder_may_reveal_and_the_sixth_reveal_in_an_hour_is_refused(
    owner_client: APIClient,
    member: tuple[APIClient, Any],
    register: Any,
    folks: dict[str, Any],
    reauthenticated: None,
) -> None:
    client, membership = member
    held = register(
        nickname="Joint",
        account_number="9876543210",
        last4=None,
        holders=[
            {"person_id": str(folks["owner"]), "legal_pct": "50"},
            {"person_id": str(membership.person_id), "legal_pct": "50"},
        ],
    ).json()
    bears_only = register(
        nickname="Bears",
        account_number="5555666677",
        last4=None,
        institution_code="SBI",
        holders=[
            {"person_id": str(folks["mother"]), "legal_pct": "100", "responsibility_pct": "0"},
            {"person_id": str(membership.person_id), "legal_pct": "0", "responsibility_pct": "100"},
        ],
    ).json()
    assert reveal(client, held["id"]).json()["account_number"] == "9876543210"
    refused = reveal(client, bears_only["id"])
    assert refused.status_code == 403 and refused.json()["code"] == "not_a_holder"
    for _ in range(4):
        assert reveal(client, held["id"]).status_code == 200
    sixth = reveal(client, held["id"])
    assert sixth.status_code == 429 and sixth.json()["code"] == "rate_limited"
    assert reveal(owner_client, held["id"]).status_code == 200  # the limit is per person


def test_an_account_with_only_the_last_four_has_nothing_to_reveal(
    owner_client: APIClient, register: Any, reauthenticated: None
) -> None:
    response = reveal(owner_client, register().json()["id"])
    assert response.status_code == 422 and response.json()["code"] == "no_full_number"


def test_no_other_response_contains_the_full_number(
    owner_client: APIClient, account: dict[str, Any], folks: dict[str, Any]
) -> None:
    responses = [
        owner_client.get("/api/v1/financial-accounts").content,
        owner_client.get(f"/api/v1/financial-accounts/{account['id']}").content,
        owner_client.get(f"/api/v1/financial-accounts/{account['id']}/balance").content,
        owner_client.get(f"/api/v1/financial-accounts/{account['id']}/holdings").content,
        owner_client.get("/api/v1/institutions").content,
        json.dumps(account).encode(),
        post(
            owner_client,
            "/financial-accounts/duplicate-check",
            {"type": "savings", "institution_code": "HDFC", "account_number": NUMBER},
        ).content,
    ]
    for body in responses:
        assert NUMBER.encode() not in body and b"1234-5678" not in body
    assert account["last4"] == "9012" and account["has_full_number"] is True
    audit_text = json.dumps(list(AuditRecord.objects.values_list("before", "after")))
    assert NUMBER not in audit_text and "1234 5678" not in audit_text


def test_changing_the_number_is_audited_without_it_and_the_duplicate_check_matches_by_index(
    owner_client: APIClient, account: dict[str, Any], reauthenticated: None
) -> None:
    url = f"/api/v1/financial-accounts/{account['id']}"
    changed = owner_client.patch(url, {"account_number": "999988887777"}, format="json")
    assert changed.status_code == 200 and changed.json()["last4"] == "7777"
    assert reveal(owner_client, account["id"]).json()["account_number"] == "999988887777"
    record = AuditRecord.objects.get(action="number_change")
    assert record.after == {
        "number_set": True,
        "last4": "7777",
    } and "999988887777" not in json.dumps(record.after)
    same = post(
        owner_client,
        "/financial-accounts/duplicate-check",
        {"type": "savings", "institution_code": "HDFC", "account_number": "9999 8888-7777"},
    )
    assert [r["id"] for r in same.json()] == [account["id"]]
    cleared = owner_client.patch(url, {"account_number": None}, format="json")
    assert cleared.json()["has_full_number"] is False and cleared.json()["last4"] == "7777"
    assert owner_client.patch(url, {"account_number": "12"}, format="json").status_code == 400
    assert owner_client.patch(url, {"account_number": "ab"}, format="json").status_code == 400


def test_bad_numbers_are_refused_by_the_duplicate_check_and_the_service(
    owner_client: APIClient,
) -> None:
    assert (
        post(
            owner_client,
            "/financial-accounts/duplicate-check",
            {"type": "savings", "institution_code": "HDFC", "account_number": "12"},
        ).status_code
        == 400
    )
    assert (
        post(
            owner_client,
            "/financial-accounts/duplicate-check",
            {"type": "savings", "institution_code": "HDFC", "last4": "12"},
        ).status_code
        == 400
    )
    assert (
        post(
            owner_client,
            "/financial-accounts/duplicate-check",
            {"type": "savings", "last4": "1234"},
        ).json()
        == []
    )
