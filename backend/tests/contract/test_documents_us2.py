"""T050 (contract part): link endpoints."""

from __future__ import annotations

import uuid
from itertools import count
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

pytestmark = pytest.mark.django_db
_keys = count(1)


def key() -> str:
    return f"us2-contract-key-{next(_keys):08d}"


def upload(client: APIClient, data: bytes = b"%PDF-1.7\nlinked") -> str:
    r = client.post(
        "/api/v1/documents", {"file": SimpleUploadedFile("a.pdf", data)}, format="multipart"
    )
    return str(r.json()["document"]["id"])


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


def test_link_list_unlink_and_record_documents(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    doc, target = upload(owner_client), entry(owner_client, accounts["hdfc"])
    body = {
        "target_type": "journal_entry",
        "target_id": target,
        "locator": {"page": 2},
        "is_evidence": True,
    }
    created = owner_client.post(
        f"/api/v1/documents/{doc}/links", body, format="json", HTTP_IDEMPOTENCY_KEY=key()
    )
    assert created.status_code == 201
    link = created.json()
    assert link["label"].endswith("Pharmacy") and link["locator"] == {"page": 2}
    assert link["state"] == "active" and link["is_evidence"] is True
    same_key = created.wsgi_request.headers.get("Idempotency-Key")
    assert same_key
    duplicate = owner_client.post(
        f"/api/v1/documents/{doc}/links", body, format="json", HTTP_IDEMPOTENCY_KEY=key()
    )
    assert duplicate.status_code == 409 and duplicate.json()["code"] == "already_linked"
    listed = owner_client.get(f"/api/v1/documents/{doc}/links").json()
    assert [row["id"] for row in listed] == [link["id"]]
    assert owner_client.get(f"/api/v1/documents/{doc}").json()["links"][0]["id"] == link["id"]
    record = owner_client.get(f"/api/v1/records/journal_entry/{target}/documents").json()
    assert record[0]["link"]["id"] == link["id"] and record[0]["document"]["id"] == doc
    assert owner_client.delete(f"/api/v1/document-links/{link['id']}").status_code == 204
    assert owner_client.delete(f"/api/v1/document-links/{link['id']}").status_code == 404
    assert owner_client.get(f"/api/v1/documents/{doc}/links").json() == []


def test_problem_responses(owner_client: APIClient, accounts: dict[str, Any]) -> None:
    doc, target = upload(owner_client), entry(owner_client, accounts["hdfc"])

    def post(body: dict[str, Any], **kw: Any) -> Any:
        return owner_client.post(
            f"/api/v1/documents/{doc}/links", body, format="json", HTTP_IDEMPOTENCY_KEY=key(), **kw
        )

    assert post({"target_type": "spaceship", "target_id": target}).status_code == 422
    assert post({"target_type": "journal_entry", "target_id": str(uuid.uuid4())}).status_code == 404
    assert (
        post({"target_type": "journal_entry", "target_id": target, "bogus": 1}).status_code == 400
    )
    bad_locator = post(
        {"target_type": "journal_entry", "target_id": target, "locator": {"colour": "red"}}
    )
    assert bad_locator.status_code == 400
    no_key = owner_client.post(
        f"/api/v1/documents/{doc}/links",
        {"target_type": "journal_entry", "target_id": target},
        format="json",
    )
    assert no_key.status_code == 400
    assert owner_client.get(f"/api/v1/records/spaceship/{target}/documents").status_code == 422
    missing = owner_client.get(f"/api/v1/records/journal_entry/{uuid.uuid4()}/documents")
    assert missing.status_code == 404
