"""Sharing headline totals (FR-011a): grant, read, withdraw, audit."""

from __future__ import annotations

from typing import Any

import pytest

from pfm.audit.infrastructure.models import AuditRecord
from tests.integration.accounts.conftest import inr

pytestmark = pytest.mark.django_db
BASE = "/api/v1/dashboard"
_n = iter(range(10_000))


def post(client: Any, path: str, body: dict[str, Any] | None = None) -> Any:
    return client.post(
        f"{BASE}{path}",
        body or {},
        format="json",
        HTTP_IDEMPOTENCY_KEY=f"nw-share-key-{next(_n):08d}",
    )


def test_owner_grants_member_reads_headlines_then_owner_withdraws(
    owner_client: Any, member: Any, register: Any
) -> None:
    register(nickname="HDFC", opening_balance=inr("5000.00"))
    client, membership = member
    assert client.get(f"{BASE}/shared-with-me").json() == []
    r = post(owner_client, "/shares", {"grantee_person_id": str(membership.person_id)})
    assert r.status_code == 201 and r.json()["active"]
    share = r.json()
    assert [s["id"] for s in owner_client.get(f"{BASE}/shares").json()] == [share["id"]]
    (headline,) = client.get(f"{BASE}/shared-with-me").json()
    assert set(headline) == {
        "grantor_name",
        "as_of",
        "generated_at",
        "net_worth",
        "assets",
        "liabilities",
        "net_savings",
        "savings_rate",
        "available_after_dues",
    }
    assert headline["net_worth"]["amount"] == "5000.00" and headline["grantor_name"] == "Owner"
    # the member still cannot see household drill-down
    assert client.get(f"{BASE}/balance-sheet", {"scope": "household"}).status_code == 403
    out = post(owner_client, f"/shares/{share['id']}/withdraw")
    assert out.status_code == 200 and not out.json()["active"] and out.json()["withdrawn_at"]
    assert client.get(f"{BASE}/shared-with-me").json() == []  # unreadable at once
    assert owner_client.get(f"{BASE}/shares").json() == []
    again = post(owner_client, "/shares", {"grantee_person_id": str(membership.person_id)})
    assert again.status_code == 201 and again.json()["id"] != share["id"]
    actions = list(
        AuditRecord.objects.filter(action__startswith="dashboard.share").values_list(
            "action", flat=True
        )
    )
    assert sorted(actions) == [
        "dashboard.share_granted",
        "dashboard.share_granted",
        "dashboard.share_withdrawn",
    ]


def test_grant_rules(owner_client: Any, member: Any, folks: dict[str, Any]) -> None:
    _, membership = member
    owner_person = folks["owner"]
    assert (
        post(owner_client, "/shares", {"grantee_person_id": str(owner_person)}).json()["code"]
        == "cannot_share_with_self"
    )
    assert (
        post(owner_client, "/shares", {"grantee_person_id": str(folks["friend"])}).json()["code"]
        == "not_a_member"
    )
    assert post(owner_client, "/shares", {"grantee_person_id": "nope"}).status_code == 422
    ok = post(owner_client, "/shares", {"grantee_person_id": str(membership.person_id)})
    assert ok.status_code == 201
    dup = post(owner_client, "/shares", {"grantee_person_id": str(membership.person_id)})
    assert dup.status_code == 409 and dup.json()["code"] == "already_shared"


def test_withdraw_unknown_share_and_double_withdraw(owner_client: Any, member: Any) -> None:
    import uuid

    _, membership = member
    assert post(owner_client, f"/shares/{uuid.uuid4()}/withdraw").status_code == 404
    share = post(owner_client, "/shares", {"grantee_person_id": str(membership.person_id)}).json()
    assert post(owner_client, f"/shares/{share['id']}/withdraw").status_code == 200
    assert post(owner_client, f"/shares/{share['id']}/withdraw").status_code == 404


def test_a_body_that_is_not_an_object_is_refused_in_words(owner_client: Any) -> None:
    r = owner_client.post(
        f"{BASE}/shares", [1, 2], format="json", HTTP_IDEMPOTENCY_KEY="nw-share-key-list0001"
    )
    assert r.status_code == 422
