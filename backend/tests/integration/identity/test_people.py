"""T021: people service and API (F02 FR-010)."""

from __future__ import annotations

import uuid
from itertools import count
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.audit.infrastructure.models import AuditRecord
from pfm.identity.application import people
from pfm.identity.infrastructure.models import Person

pytestmark = pytest.mark.django_db
_keys = count(1)


def post(client: APIClient, url: str, body: dict[str, Any]) -> Any:
    return client.post(
        f"/api/v1{url}", body, format="json", HTTP_IDEMPOTENCY_KEY=f"ppl-key-{next(_keys):012d}"
    )


def test_the_owner_adds_a_person_who_need_not_use_the_platform(owner_client: APIClient) -> None:
    created = post(
        owner_client, "/people", {"display_name": "  Asha Rao ", "relationship": "spouse"}
    )
    assert created.status_code == 201, created.json()
    body = created.json()
    assert body["display_name"] == "Asha Rao" and body["relationship"] == "spouse"
    assert (
        body["in_household"] is True
        and body["is_platform_user"] is False
        and body["active"] is True
    )
    names = {p["display_name"]: p for p in owner_client.get("/api/v1/people").json()["results"]}
    assert set(names) == {"Owner", "Asha Rao"}
    assert names["Owner"]["is_platform_user"] is True
    assert AuditRecord.objects.filter(action="create", object_type="person").count() == 1


def test_adding_is_idempotent_and_refuses_a_duplicate_name(owner_client: APIClient) -> None:
    key = "ppl-same-key-0000000001"

    def send() -> Any:
        return owner_client.post(
            "/api/v1/people", {"display_name": "Asha"}, format="json", HTTP_IDEMPOTENCY_KEY=key
        )

    assert send().json() == send().json()
    assert Person.objects.filter(display_name="Asha").count() == 1
    again = post(owner_client, "/people", {"display_name": "asha"})
    assert again.status_code == 409
    assert (
        owner_client.post("/api/v1/people", {"display_name": "X"}, format="json").status_code == 400
    )  # no key


def test_unknown_fields_and_blank_names_are_refused(owner_client: APIClient) -> None:
    assert (
        post(owner_client, "/people", {"display_name": "A", "pan_number": "x"}).status_code == 400
    )
    assert (
        post(owner_client, "/people", {"display_name": "A", "relationship": "boss"}).status_code
        == 400
    )
    assert post(owner_client, "/people", {"display_name": ""}).status_code == 400


def test_rename_and_change_relationship_are_audited(owner_client: APIClient) -> None:
    person = post(owner_client, "/people", {"display_name": "Asha"}).json()
    done = owner_client.patch(
        f"/api/v1/people/{person['id']}",
        {"display_name": "Asha R", "relationship": "friend", "in_household": False},
        format="json",
    )
    assert done.status_code == 200, done.json()
    assert done.json()["display_name"] == "Asha R" and done.json()["in_household"] is False
    record = AuditRecord.objects.get(action="update", object_type="person")
    assert record.before["display_name"] == "Asha" and record.after["display_name"] == "Asha R"
    assert (
        owner_client.patch(
            f"/api/v1/people/{person['id']}", {"display_name": " "}, format="json"
        ).status_code
        == 400
    )
    assert (
        owner_client.patch(f"/api/v1/people/{person['id']}", {"nope": 1}, format="json").status_code
        == 400
    )


def test_deactivate_reactivate_and_the_guard(owner_client: APIClient) -> None:
    person = post(owner_client, "/people", {"display_name": "Asha"}).json()
    url = f"/api/v1/people/{person['id']}"
    people._guards.append(lambda pid: "holds 50% of HDFC Savings")
    try:
        blocked = owner_client.patch(url, {"active": False}, format="json")
        assert blocked.status_code == 409
        assert "holds 50% of HDFC Savings" in blocked.json()["detail"]
    finally:
        people._guards.clear()
    off = owner_client.patch(url, {"active": False}, format="json")
    assert off.status_code == 200 and off.json()["active"] is False
    assert AuditRecord.objects.filter(action="deactivate", object_type="person").count() == 1
    assert owner_client.patch(url, {"active": True}, format="json").json()["active"] is True
    assert people.list_people(include_inactive=False)  # at least the owner


def test_members_and_strangers_cannot_manage_people(
    owner_client: APIClient, member: tuple[APIClient, Any]
) -> None:
    client, _ = member
    person = post(owner_client, "/people", {"display_name": "Asha"}).json()
    assert client.get("/api/v1/people").status_code == 200  # members can see who exists
    assert post(client, "/people", {"display_name": "Bo"}).status_code == 404
    assert (
        client.patch(
            f"/api/v1/people/{person['id']}", {"display_name": "X"}, format="json"
        ).status_code
        == 404
    )
    assert (
        owner_client.patch(
            f"/api/v1/people/{uuid.uuid4()}", {"display_name": "X"}, format="json"
        ).status_code
        == 404
    )


def test_service_guards_called_directly(household: Any) -> None:
    from pfm.audit.application.services import AuditActor
    from pfm.common.problems import NotVisible, Problem
    from pfm.identity.application.membership import actor_for

    owner = actor_for(household["owner"].pk)
    audit = AuditActor("user", str(household["owner"].pk), "api", "")
    with pytest.raises(Problem, match="name"):
        people.create(owner, audit, display_name="   ")
    person = people.create(owner, audit, display_name="Asha")
    with pytest.raises(Problem, match="name"):
        people.update(owner, audit, person.id, {"display_name": "  "})
    with pytest.raises(NotVisible):
        people.get_person(uuid.uuid4())
    # an inactive person who is already inactive stays so; setting active=False twice is harmless
    people.update(owner, audit, person.id, {"active": False})
    again = people.update(owner, audit, person.id, {"active": False})
    assert again.active is False
    people.register_deactivation_guard(lambda pid: None)  # a guard that has no objection
    try:
        other = people.create(owner, audit, display_name="Bo")
        assert people.update(owner, audit, other.id, {"active": False}).active is False
    finally:
        people._guards.clear()
