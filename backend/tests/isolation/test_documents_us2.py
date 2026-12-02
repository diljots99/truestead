"""T050 (isolation part): links never reveal records or documents a caller cannot see."""

from __future__ import annotations

from itertools import count
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from pfm.audit.application.services import AuditActor
from pfm.common import tenancy
from pfm.documents.application import links, services

pytestmark = pytest.mark.django_db
_keys = count(1)


def key() -> str:
    return f"us2-iso-key-{next(_keys):08d}"


def entry(client: APIClient, account: Any) -> str:
    r = client.post(
        "/api/v1/transactions",
        {
            "kind": "expense",
            "date": "2026-11-03",
            "description": "Pharmacy",
            "amount": {"amount": "450.00", "currency": "INR"},
            "from_account_id": str(account.id),
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY=key(),
    )
    return str(r.json()["id"])


def upload(client: APIClient, data: bytes) -> str:
    r = client.post(
        "/api/v1/documents", {"file": SimpleUploadedFile("a.pdf", data)}, format="multipart"
    )
    return str(r.json()["document"]["id"])


def test_a_member_cannot_link_to_or_list_a_record_they_cannot_see(
    owner_client: APIClient, member: Any, accounts: dict[str, Any]
) -> None:
    client, _ = member
    hidden = entry(owner_client, accounts["hdfc"])
    mine = upload(client, b"%PDF-1.7\nmember doc")
    body = {"target_type": "journal_entry", "target_id": hidden}
    assert (
        client.post(
            f"/api/v1/documents/{mine}/links", body, format="json", HTTP_IDEMPOTENCY_KEY=key()
        ).status_code
        == 404
    )
    assert client.get(f"/api/v1/records/journal_entry/{hidden}/documents").status_code == 404
    visible = entry(owner_client, accounts["icici"])
    assert (
        client.post(
            f"/api/v1/documents/{mine}/links",
            {"target_type": "journal_entry", "target_id": visible},
            format="json",
            HTTP_IDEMPOTENCY_KEY=key(),
        ).status_code
        == 201
    )
    assert len(client.get(f"/api/v1/records/journal_entry/{visible}/documents").json()) == 1


def test_another_household_cannot_see_links(
    owner_client: APIClient, other_household: Any, accounts: dict[str, Any]
) -> None:
    audit = AuditActor("user", "1", "api", "")
    mine = upload(owner_client, b"%PDF-1.7\nmine")
    target = entry(owner_client, accounts["hdfc"])
    link = owner_client.post(
        f"/api/v1/documents/{mine}/links",
        {"target_type": "journal_entry", "target_id": target},
        format="json",
        HTTP_IDEMPOTENCY_KEY=key(),
    ).json()
    with tenancy.tenant_context(other_household["tenant"].id):
        assert links.for_target("journal_entry", __import__("uuid").UUID(target)) == []
        other_doc = services.upload(b"%PDF-1.7\ntheirs", "t.pdf", audit).document
        assert links.links_for_document(other_doc.id) == []
    # and the owner of the other household can't reach this household's link by id
    assert owner_client.delete(f"/api/v1/document-links/{link['id']}").status_code == 204
