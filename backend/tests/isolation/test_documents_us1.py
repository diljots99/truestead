"""T033: households and members only ever see what they may (SC-010, FR-033)."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from pfm.audit.application.services import AuditActor
from pfm.common import tenancy
from pfm.documents.application import links, services
from pfm.documents.infrastructure.models import Document

pytestmark = pytest.mark.django_db
PDF = b"%PDF-1.7\nshared body"
AUDIT = AuditActor("user", "1", "api", "")


def upload(client: APIClient, data: bytes = PDF) -> str:
    response = client.post(
        "/api/v1/documents", {"file": SimpleUploadedFile("a.pdf", data)}, format="multipart"
    )
    return str(response.json()["document"]["id"])


def test_another_household_cannot_read_list_or_deduplicate_against_a_document(
    owner_client: APIClient, other_household: Any
) -> None:
    with tenancy.tenant_context(other_household["tenant"].id):
        theirs = str(services.upload(PDF, "theirs.pdf", AUDIT).document.id)
    assert owner_client.get(f"/api/v1/documents/{theirs}").status_code == 404
    assert owner_client.get(f"/api/v1/documents/{theirs}/content").status_code == 404
    assert (
        owner_client.patch(
            f"/api/v1/documents/{theirs}", {"details_version": 1, "notes": "x"}, format="json"
        ).status_code
        == 404
    )
    assert owner_client.get("/api/v1/documents").json()["results"] == []
    own = upload(owner_client)  # the same bytes: stored separately, not merged with theirs
    assert own != theirs
    with tenancy.tenant_context(other_household["tenant"].id):
        assert Document.objects.count() == 1


def test_a_member_sees_only_their_uploads_and_documents_on_records_they_can_see(
    owner_client: APIClient, member: Any, accounts: dict[str, Any]
) -> None:
    client, _ = member
    owner_doc = upload(owner_client, PDF + b"owner")
    member_doc = upload(client, PDF + b"member")
    ids = {d["id"] for d in client.get("/api/v1/documents").json()["results"]}
    assert ids == {member_doc}
    assert client.get(f"/api/v1/documents/{owner_doc}").status_code == 404
    assert client.get(f"/api/v1/documents/{owner_doc}/content").status_code == 404
    # link the owner's document to an entry on an account the member holds: now visible
    entry = _entry_on(owner_client, accounts["icici"])
    links.link(AUDIT, uuid.UUID(owner_doc), "journal_entry", entry)
    assert client.get(f"/api/v1/documents/{owner_doc}").status_code == 200
    # ...and one linked only to an entry on an account they cannot see stays hidden
    hidden_doc = upload(owner_client, PDF + b"hidden")
    links.link(
        AUDIT, uuid.UUID(hidden_doc), "journal_entry", _entry_on(owner_client, accounts["hdfc"])
    )
    assert client.get(f"/api/v1/documents/{hidden_doc}").status_code == 404
    listed = {d["id"] for d in client.get("/api/v1/documents").json()["results"]}
    assert listed == {member_doc, owner_doc}


def _entry_on(client: APIClient, account: Any) -> Any:
    """A posted expense paid from `account`, made through the API."""
    from itertools import count

    response = client.post(
        "/api/v1/transactions",
        {
            "kind": "expense",
            "date": "2026-11-03",
            "description": "Pharmacy",
            "amount": {"amount": "450.00", "currency": "INR"},
            "from_account_id": str(account.id),
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY=f"iso-key-{next(count(1))}-{uuid.uuid4().hex[:8]}",
    )
    assert response.status_code == 201, response.content
    return uuid.UUID(response.json()["id"])


def test_quarantined_and_purged_documents_are_never_visible(
    owner_client: APIClient,
) -> None:
    doc = upload(owner_client)
    Document.objects.filter(id=doc).update(lifecycle="in_bin")
    assert owner_client.get(f"/api/v1/documents/{doc}").status_code == 404
    assert owner_client.get("/api/v1/documents").json()["results"] == []
    assert services.get_document(uuid.UUID(doc)).lifecycle == "in_bin"
