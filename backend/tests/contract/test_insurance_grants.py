"""T094: access grants, guests and the isolation of what each person can see."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.identity.infrastructure.models import Membership, Person
from tests.conftest import make_user
from tests.support import insurance as ins


@pytest.fixture
def owner_id(household: Any) -> Any:
    return Membership.objects.get(user=household["owner"]).person_id


@pytest.fixture
def policy(owner_client: Any, owner_id: Any) -> str:
    created = ins.post(
        owner_client,
        "/policies",
        ins.policy_body(
            owner_id,
            nominees=[{"display_name": "A. Sample", "share_percent": "100"}],
        ),
    )
    return str(created.data["id"])


@pytest.fixture
def guest(household: Any) -> tuple[APIClient, Any]:
    user = make_user("guest@example.test")
    person = Person.objects.create(display_name="Guest", kind=Person.Kind.OTHER, in_household=False)
    membership = Membership.objects.create(user=user, role=Membership.Role.GUEST, person=person)
    client = APIClient()
    client.force_authenticate(user)
    return client, membership


def grant_body(person_id: Any, policy_id: str, **extra: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "grantee_person_id": str(person_id),
        "areas": [{"policy_id": policy_id, "area": "details", "access": "read"}],
    }
    body.update(extra)
    return body


def test_guest_sees_nothing_without_a_grant(guest: Any, policy: str) -> None:
    client, _ = guest
    assert ins.get(client, "/policies").data["items"] == []
    assert ins.get(client, f"/policies/{policy}").status_code == 404
    assert ins.get(client, "/my-access").data == []


def test_grant_lifecycle(owner_client: Any, guest: Any, policy: str) -> None:
    client, membership = guest
    created = ins.post(owner_client, "/grants", grant_body(membership.person_id, policy))
    assert created.status_code == 201, created.data
    gid = created.data["id"]
    seen = ins.get(client, f"/policies/{policy}")
    assert seen.status_code == 200 and "nominees" not in seen.data
    assert seen.data["areas"] == ["details"]
    assert ins.get(client, "/my-access").data[0]["policy_id"] == policy
    assert ins.patch(client, f"/policies/{policy}", {"notes": "x"}).status_code == 403
    widened = ins.patch(
        owner_client,
        f"/grants/{gid}",
        {
            "areas": [
                {"policy_id": policy, "area": "details", "access": "read_write"},
                {"policy_id": policy, "area": "nominees", "access": "read"},
            ]
        },
    )
    assert widened.status_code == 200 and len(widened.data["areas"]) == 2
    edited = ins.patch(client, f"/policies/{policy}", {"notes": "Written by a guest"})
    assert edited.status_code == 200 and edited.data["fact_status"] == "Inferred"
    assert "nominees" in ins.get(client, f"/policies/{policy}").data
    assert ins.get(owner_client, "/grants").data["items"][0]["status"] == "active"
    extended = ins.patch(owner_client, f"/grants/{gid}", {"expires_at": "2027-06-01T00:00:00Z"})
    assert extended.status_code == 200
    revoked = ins.post(owner_client, f"/grants/{gid}/revoke")
    assert revoked.data["status"] == "revoked"
    assert ins.get(client, f"/policies/{policy}").status_code == 404
    assert ins.post(owner_client, f"/grants/{gid}/revoke").status_code == 409
    assert ins.patch(owner_client, f"/grants/{gid}", {"areas": []}).status_code == 409


def test_grant_validation(owner_client: Any, owner_id: Any, guest: Any, policy: str) -> None:
    _, membership = guest
    pid = membership.person_id
    assert ins.post(owner_client, "/grants", grant_body(uuid.uuid4(), policy)).status_code == 422
    assert ins.post(owner_client, "/grants", grant_body(owner_id, policy)).status_code == 422
    assert (
        ins.post(owner_client, "/grants", {"grantee_person_id": str(pid), "areas": []}).status_code
        == 422
    )
    ghost = ins.post(owner_client, "/grants", grant_body(pid, str(uuid.uuid4())))
    assert ghost.status_code == 404
    past = ins.post(
        owner_client, "/grants", grant_body(pid, policy, expires_at="2020-01-01T00:00:00Z")
    )
    assert past.status_code == 422
    assert ins.patch(owner_client, f"/grants/{uuid.uuid4()}", {"areas": []}).status_code == 404
    assert ins.post(owner_client, f"/grants/{uuid.uuid4()}/revoke").status_code == 404


def test_member_cannot_manage_grants(owner_client: Any, member: Any, policy: str) -> None:
    client, membership = member
    assert ins.get(client, "/grants").status_code == 403
    assert ins.post(client, "/grants", grant_body(membership.person_id, policy)).status_code == 403


def test_expired_grant_stops_working(
    owner_client: Any, guest: Any, policy: str, fixed_clock: Any
) -> None:
    client, membership = guest
    ins.post(
        owner_client,
        "/grants",
        grant_body(membership.person_id, policy, expires_at="2026-12-05T00:00:00Z"),
    )
    assert ins.get(client, f"/policies/{policy}").status_code == 200
    ins.move_clock(fixed_clock, 10)
    assert ins.get(client, f"/policies/{policy}").status_code == 404
    listed = ins.get(owner_client, "/grants").data["items"][0]
    assert listed["status"] == "expired"


def test_unrelated_user_without_membership_is_refused() -> None:
    client = APIClient()
    assert ins.get(client, "/policies").status_code in (401, 403)
