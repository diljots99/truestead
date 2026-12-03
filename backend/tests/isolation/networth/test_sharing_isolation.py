"""T084: sharing cannot be used to widen access."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.common import tenancy

pytestmark = pytest.mark.django_db
BASE = "/api/v1/dashboard"


def post(client: Any, path: str, body: dict[str, Any] | None = None) -> Any:
    return client.post(
        f"{BASE}{path}", body or {}, format="json", HTTP_IDEMPOTENCY_KEY=f"iso-{uuid.uuid4().hex}"
    )


def test_a_member_cannot_grant_withdraw_or_list_shares(
    member: Any, owner_client: Any, folks: dict[str, Any]
) -> None:
    client, membership = member
    assert post(client, "/shares", {"grantee_person_id": str(folks["owner"])}).status_code == 403
    assert client.get(f"{BASE}/shares").status_code == 403
    share = post(owner_client, "/shares", {"grantee_person_id": str(membership.person_id)}).json()
    assert post(client, f"/shares/{share['id']}/withdraw").status_code == 403


def test_shared_response_carries_no_items_or_links(owner_client: Any, member: Any) -> None:
    client, membership = member
    post(owner_client, "/shares", {"grantee_person_id": str(membership.person_id)})
    text = client.get(f"{BASE}/shared-with-me").content.decode()
    for forbidden in ("items", "lines", "href", "link", "source", "unknown"):
        assert forbidden not in text


def test_another_household_sees_nothing_and_cannot_withdraw(
    owner_client: Any, member: Any, other_household: Any
) -> None:
    _, membership = member
    share = post(owner_client, "/shares", {"grantee_person_id": str(membership.person_id)}).json()
    other = APIClient()
    other.force_authenticate(other_household["owner"])
    tenancy.activate_tenant(other_household["tenant"].id)
    assert other.get(f"{BASE}/shares").json() == []
    assert post(other, f"/shares/{share['id']}/withdraw").status_code == 404
    assert other.get(f"{BASE}/shared-with-me").json() == []
