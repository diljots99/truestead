"""T084: US8 scenarios 1 to 3, and evidence turning Inferred into Verified."""

from __future__ import annotations

from itertools import count
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from pfm.audit.infrastructure.models import AuditRecord
from pfm.ledger.infrastructure.models import EntryNote, JournalEntry

pytestmark = pytest.mark.django_db
_keys = count(1)
PDF = b"%PDF-1.7\n" + b"receipt body " * 40


def key() -> str:
    return f"us8-key-{next(_keys):012d}"


def inr(amount: str) -> dict[str, str]:
    return {"amount": amount, "currency": "INR"}


def expense(client: APIClient, accounts: dict[str, Any], **extra: Any) -> dict[str, Any]:
    response = client.post(
        "/api/v1/transactions",
        {
            "kind": "expense",
            "date": "2026-11-03",
            "description": "Pharmacy",
            "amount": inr("450.00"),
            "from_account_id": str(accounts["hdfc"].id),
            **extra,
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY=key(),
    )
    assert response.status_code == 201, response.json()
    return response.json()  # type: ignore[no-any-return]


def attach(
    client: APIClient, entry_id: str, data: bytes = PDF, name: str = "receipt.pdf", **fields: Any
) -> Any:
    return client.post(
        f"/api/v1/entries/{entry_id}/attachments",
        {"file": SimpleUploadedFile(name, data, content_type="application/pdf"), **fields},
        format="multipart",
        HTTP_IDEMPOTENCY_KEY=key(),
    )


def test_scenario_1_a_receipt_is_stored_unaltered_and_linked_as_evidence(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    entry = expense(owner_client, accounts)
    assert entry["status"] == "Inferred"
    response = attach(owner_client, entry["id"], is_evidence="true")
    assert response.status_code == 201, response.json()
    body = response.json()
    assert body["media_type"] == "application/pdf"
    assert body["is_evidence"] is True
    assert body["deduplicated"] is False
    assert len(body["sha256"]) == 64
    shown = owner_client.get(f"/api/v1/entries/{entry['id']}").json()
    assert shown["status"] == "Verified"
    assert [a["sha256"] for a in shown["attachments"]] == [body["sha256"]]
    download = owner_client.get(f"/api/v1/documents/{body['document_id']}/content")
    assert download.status_code == 200
    assert download.content == PDF  # byte for byte
    assert "attachment" in download["Content-Disposition"]
    assert download["X-Content-Type-Options"] == "nosniff"


def test_an_attachment_that_is_not_evidence_leaves_the_status_alone(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    entry = expense(owner_client, accounts)
    assert attach(owner_client, entry["id"]).status_code == 201
    assert owner_client.get(f"/api/v1/entries/{entry['id']}").json()["status"] == "Inferred"
    again = attach(owner_client, entry["id"], is_evidence="true")  # now marked as evidence
    assert again.status_code == 201
    assert again.json()["is_evidence"] is True
    assert owner_client.get(f"/api/v1/entries/{entry['id']}").json()["status"] == "Verified"


def test_scenario_2_the_same_file_twice_links_the_existing_copy(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    first_entry = expense(owner_client, accounts)
    second_entry = expense(owner_client, accounts)
    one = attach(owner_client, first_entry["id"]).json()
    two = attach(owner_client, second_entry["id"], name="copy.pdf").json()
    assert two["deduplicated"] is True
    assert two["document_id"] == one["document_id"]
    same_entry = attach(owner_client, first_entry["id"], name="again.pdf").json()
    assert same_entry["deduplicated"] is True
    shown = owner_client.get(f"/api/v1/entries/{first_entry['id']}").json()
    assert len(shown["attachments"]) == 1


def test_scenario_3_editing_the_note_changes_no_money_and_is_audited(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    entry = expense(owner_client, accounts)
    lines_before = owner_client.get(f"/api/v1/entries/{entry['id']}").json()["lines"]
    first = owner_client.put(
        f"/api/v1/entries/{entry['id']}/notes", {"text": "for mum's medicines"}, format="json"
    )
    assert first.status_code == 200 and first.json()["version"] == 1
    second = owner_client.put(
        f"/api/v1/entries/{entry['id']}/notes", {"text": "mum's medicines, Nov"}, format="json"
    )
    assert second.json()["version"] == 2
    shown = owner_client.get(f"/api/v1/entries/{entry['id']}").json()
    assert shown["note"] == "mum's medicines, Nov"
    assert shown["lines"] == lines_before
    assert EntryNote.objects.filter(entry_id=entry["id"]).count() == 2  # history kept
    assert AuditRecord.objects.filter(action="note", object_id=entry["id"]).count() == 2
    cleared = owner_client.put(f"/api/v1/entries/{entry['id']}/notes", {"text": ""}, format="json")
    assert cleared.json()["text"] is None
    assert owner_client.get(f"/api/v1/entries/{entry['id']}").json()["note"] is None


def test_status_changes_need_a_reason_and_keep_history(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    entry = expense(owner_client, accounts)

    def change(body: dict[str, Any]) -> Any:
        return owner_client.post(
            f"/api/v1/entries/{entry['id']}/status", body, format="json", HTTP_IDEMPOTENCY_KEY=key()
        )

    assert (
        change({"status": "Verified", "reason": "  "}).status_code == 400
        or change({"status": "Verified", "reason": "  "}).status_code == 422
    )
    ok = change(
        {
            "status": "Verified",
            "reason": "checked against the bill",
            "evidence_ref": {"bill": "no. 12"},
        }
    )
    assert ok.status_code == 201, ok.json()
    assert owner_client.get(f"/api/v1/entries/{entry['id']}").json()["status"] == "Verified"
    assert change({"status": "Mystery", "reason": "x"}).status_code == 400
    draft = owner_client.post(
        "/api/v1/transactions",
        {
            "kind": "expense",
            "date": "2026-11-03",
            "description": "draft",
            "amount": inr("1.00"),
            "from_account_id": str(accounts["hdfc"].id),
            "post": False,
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY=key(),
    ).json()
    refused = owner_client.post(
        f"/api/v1/entries/{draft['id']}/status",
        {"status": "Verified", "reason": "x"},
        format="json",
        HTTP_IDEMPOTENCY_KEY=key(),
    )
    assert refused.status_code == 422
    assert "Post the draft first" in refused.json()["detail"]


def test_unsupported_and_oversized_files_are_refused(
    owner_client: APIClient, accounts: dict[str, Any], settings: Any
) -> None:
    entry = expense(owner_client, accounts)
    bad = attach(owner_client, entry["id"], b"MZ\x90\x00 not a document", "invoice.pdf")
    assert bad.status_code == 415
    assert bad.json()["code"] == "unsupported_media_type"
    settings.DOCUMENT_MAX_BYTES = 10
    big = attach(owner_client, entry["id"])
    assert big.status_code == 413
    missing = owner_client.post(
        f"/api/v1/entries/{entry['id']}/attachments",
        {},
        format="multipart",
        HTTP_IDEMPOTENCY_KEY=key(),
    )
    assert missing.status_code == 400


def test_the_attach_is_idempotent_by_file_contents(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    entry = expense(owner_client, accounts)
    same_key = "us8-same-key-0000000001"

    def send(data: bytes) -> Any:
        return owner_client.post(
            f"/api/v1/entries/{entry['id']}/attachments",
            {"file": SimpleUploadedFile("r.pdf", data, content_type="application/pdf")},
            format="multipart",
            HTTP_IDEMPOTENCY_KEY=same_key,
        )

    first = send(PDF)
    assert first.status_code == 201
    assert send(PDF).json() == first.json()  # replay
    assert send(PDF + b"different").status_code == 409  # same key, different file


def test_members_reach_only_documents_on_entries_they_can_see(
    owner_client: APIClient, accounts: dict[str, Any], member: tuple[APIClient, Any]
) -> None:
    client, _ = member
    hidden = expense(owner_client, accounts)  # on HDFC, which the member can't see
    document = attach(owner_client, hidden["id"]).json()
    assert client.get(f"/api/v1/documents/{document['document_id']}/content").status_code == 404
    assert attach(client, hidden["id"]).status_code == 404
    assert (
        client.put(
            f"/api/v1/entries/{hidden['id']}/notes", {"text": "x"}, format="json"
        ).status_code
        == 404
    )
    visible = client.post(
        "/api/v1/transactions",
        {
            "kind": "expense",
            "date": "2026-11-03",
            "description": "Card",
            "amount": inr("10.00"),
            "from_account_id": str(accounts["icici"].id),
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY=key(),
    ).json()
    mine = attach(client, visible["id"]).json()
    assert client.get(f"/api/v1/documents/{mine['document_id']}/content").content == PDF
    import uuid

    assert client.get(f"/api/v1/documents/{uuid.uuid4()}/content").status_code == 404
    assert JournalEntry.objects.filter(id=visible["id"]).exists()
