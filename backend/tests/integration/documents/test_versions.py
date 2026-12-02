"""T102/T103: version chains through the API, expiries, and that content can't be replaced."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import DatabaseError, transaction
from rest_framework.test import APIClient

from pfm.audit.infrastructure.models import AuditRecord
from pfm.documents.application import expiry
from pfm.documents.infrastructure.models import Document

pytestmark = pytest.mark.django_db


def put(client: APIClient, text: str, **extra: Any) -> dict[str, Any]:
    r = client.post(
        "/api/v1/documents",
        {"file": SimpleUploadedFile("p.txt", text.encode()), **extra},
        format="multipart",
    )
    return r.json()["document"]  # type: ignore[no-any-return]


def supersede(client: APIClient, newer: dict[str, Any], older_id: str | None) -> Any:
    version = client.get(f"/api/v1/documents/{newer['id']}").json()["details_version"]
    return client.patch(
        f"/api/v1/documents/{newer['id']}",
        {"details_version": version, "supersedes_id": older_id},
        format="json",
    )


def test_the_list_shows_chain_heads_and_the_detail_shows_the_whole_chain(
    owner_client: APIClient,
) -> None:
    old = put(owner_client, "policy 2025", document_date="2025-04-01")
    new = put(owner_client, "policy 2026", document_date="2026-04-01")
    assert supersede(owner_client, new, old["id"]).status_code == 200
    listed = [d["id"] for d in owner_client.get("/api/v1/documents").json()["results"]]
    assert listed == [new["id"]]
    every = owner_client.get("/api/v1/documents", {"include_superseded": "true"}).json()["results"]
    assert {d["id"] for d in every} == {old["id"], new["id"]}
    detail = owner_client.get(f"/api/v1/documents/{old['id']}").json()
    assert [v["id"] for v in detail["versions"]] == [old["id"], new["id"]]
    assert detail["is_latest_version"] is False and detail["superseded_by_id"] == new["id"]
    assert [v["is_current"] for v in detail["versions"]] == [False, True]
    head = owner_client.get(f"/api/v1/documents/{new['id']}").json()
    assert head["is_latest_version"] is True and head["supersedes_id"] == old["id"]
    actions = AuditRecord.objects.filter(action__in=["supersede", "unsupersede"])
    assert actions.count() == 1
    assert supersede(owner_client, new, None).status_code == 200
    assert AuditRecord.objects.filter(action="unsupersede").count() == 1
    assert {d["id"] for d in owner_client.get("/api/v1/documents").json()["results"]} == {
        old["id"],
        new["id"],
    }


def test_cycles_self_replacement_and_double_successors_are_refused(
    owner_client: APIClient,
) -> None:
    a, b, c = (put(owner_client, f"doc {i}") for i in range(3))
    assert supersede(owner_client, b, a["id"]).status_code == 200
    cycle = supersede(owner_client, a, b["id"])
    assert cycle.status_code == 422 and cycle.json()["code"] == "supersede_cycle"
    assert supersede(owner_client, a, a["id"]).json()["code"] == "supersede_cycle"
    twice = supersede(owner_client, c, a["id"])
    assert twice.status_code == 422 and twice.json()["code"] == "invalid_details"
    import uuid

    assert supersede(owner_client, c, str(uuid.uuid4())).status_code == 404


def test_another_households_document_cannot_be_superseded(
    owner_client: APIClient, other_household: Any
) -> None:
    from pfm.audit.application.services import AuditActor
    from pfm.common import tenancy
    from pfm.documents.application import services

    mine = put(owner_client, "mine")
    with tenancy.tenant_context(other_household["tenant"].id):
        theirs = services.upload(
            b"theirs doc", "t.txt", AuditActor("user", "9", "api", "")
        ).document
    assert supersede(owner_client, mine, str(theirs.id)).status_code == 404


def test_a_binned_member_is_skipped_when_reading_a_chain(owner_client: APIClient) -> None:
    a, b, c = (put(owner_client, f"v{i}") for i in range(3))
    supersede(owner_client, b, a["id"])
    supersede(owner_client, c, b["id"])
    Document.objects.filter(id=b["id"]).update(lifecycle="in_bin")
    chain = owner_client.get(f"/api/v1/documents/{c['id']}").json()["versions"]
    assert [v["id"] for v in chain] == [a["id"], c["id"]]


def test_stored_content_can_never_be_replaced(owner_client: APIClient) -> None:
    doc = put(owner_client, "original words")
    extra = owner_client.patch(
        f"/api/v1/documents/{doc['id']}", {"details_version": 1, "sha256": "x"}, format="json"
    )
    assert extra.status_code == 400
    with pytest.raises(DatabaseError, match="immutable"), transaction.atomic():
        Document.objects.filter(id=doc["id"]).update(storage_key="somewhere/else")


def test_expiries_return_documents_up_to_the_date_and_never_bin_documents(
    owner_client: APIClient,
) -> None:
    soon = put(owner_client, "passport", doc_type="identity_document")
    renew = put(owner_client, "policy", doc_type="insurance_policy")
    far = put(owner_client, "licence", doc_type="vehicle_paper")
    for doc, values in (
        (soon, {"expires_on": "2026-12-31"}),
        (renew, {"expires_on": "2027-06-30", "renew_by": "2027-05-30"}),
        (far, {"expires_on": "2035-01-01"}),
    ):
        version = owner_client.get(f"/api/v1/documents/{doc['id']}").json()["details_version"]
        owner_client.patch(
            f"/api/v1/documents/{doc['id']}", {"details_version": version, **values}, format="json"
        )
    got = owner_client.get("/api/v1/document-vault/expiries", {"until": "2027-06-01"}).json()
    assert [d["id"] for d in got] == [soon["id"], renew["id"]]
    Document.objects.filter(id=soon["id"]).update(lifecycle="in_bin")
    got = owner_client.get("/api/v1/document-vault/expiries", {"until": "2027-06-01"}).json()
    assert [d["id"] for d in got] == [renew["id"]]
    assert owner_client.get("/api/v1/document-vault/expiries", {"until": "soon"}).status_code == 422
    assert owner_client.get("/api/v1/document-vault/expiries").status_code == 422
    assert [d["id"] for d in expiry.upcoming(dt.date(2027, 6, 1))] == [renew["id"]]


def test_a_member_sees_only_their_own_expiries(owner_client: APIClient, member: Any) -> None:
    client, _ = member
    put(owner_client, "owners", doc_type="identity_document")
    mine = put(client, "members", doc_type="identity_document")
    version = client.get(f"/api/v1/documents/{mine['id']}").json()["details_version"]
    client.patch(
        f"/api/v1/documents/{mine['id']}",
        {"details_version": version, "expires_on": "2026-12-01"},
        format="json",
    )
    got = client.get("/api/v1/document-vault/expiries", {"until": "2030-01-01"}).json()
    assert [d["id"] for d in got] == [mine["id"]]
