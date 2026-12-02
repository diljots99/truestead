"""T049: F01 attachments live in the vault's link table (FR-018)."""

from __future__ import annotations

import importlib
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection

from pfm.documents.application import links
from pfm.documents.infrastructure.models import DocumentLink
from pfm.ledger.application import evidence
from pfm.ledger.infrastructure.models import JournalEntry

pytestmark = pytest.mark.django_db
PDF = b"%PDF-1.7\nmigrated receipt"
migration = importlib.import_module(
    "pfm.ledger.infrastructure.migrations.0013_attachments_to_vault"
)


def posted_entry(client: Any, accounts: dict[str, Any]) -> JournalEntry:
    response = client.post(
        "/api/v1/transactions",
        {
            "kind": "expense",
            "date": "2026-11-03",
            "description": "Pharmacy",
            "amount": {"amount": "450.00", "currency": "INR"},
            "from_account_id": str(accounts["hdfc"].id),
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY="mig-key-000000000001",
    )
    return JournalEntry.objects.get(id=response.json()["id"])


def legacy_attachment(entry: JournalEntry, document_id: Any, evidence_flag: bool) -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO entry_attachment (id, tenant_id, entry_id, document_id, is_evidence, "
            "created_at, created_by) VALUES (gen_random_uuid(), %s, %s, %s, %s, "
            "'2026-01-02T03:04:05Z', '7')",
            [entry.tenant_id, entry.id, document_id, evidence_flag],
        )


def test_the_migration_copies_rows_once_and_keeps_their_fields(
    owner_client: Any, accounts: dict[str, Any]
) -> None:
    from pfm.audit.application.services import AuditActor
    from pfm.documents.application import services

    entry = posted_entry(owner_client, accounts)
    doc = services.upload(PDF, "r.pdf", AuditActor("user", "1", "api", "")).document
    legacy_attachment(entry, doc.id, True)
    assert DocumentLink.objects.count() == 0
    for _ in range(2):  # re-running copies nothing twice
        with connection.cursor() as cursor:
            cursor.execute(migration.COPY)
    copied = DocumentLink.objects.get()
    assert (copied.target_type, copied.target_id, copied.is_evidence) == (
        "journal_entry",
        entry.id,
        True,
    )
    assert copied.created_by == "7" and copied.created_at.isoformat().startswith("2026-01-02T03:04")
    reads = evidence.attachments_for(entry)
    assert [r["document_id"] for r in reads] == [str(doc.id)]
    with connection.cursor() as cursor:  # and the copy can be undone
        cursor.execute(migration.UNCOPY)
    assert DocumentLink.objects.count() == 0


def test_attach_writes_a_vault_link_and_the_api_shape_is_unchanged(
    owner_client: Any, accounts: dict[str, Any]
) -> None:
    entry = posted_entry(owner_client, accounts)
    response = owner_client.post(
        f"/api/v1/entries/{entry.id}/attachments",
        {"file": SimpleUploadedFile("a.pdf", PDF), "is_evidence": "true"},
        format="multipart",
        HTTP_IDEMPOTENCY_KEY="mig-key-000000000002",
    )
    assert response.status_code == 201
    assert set(response.json()) == {
        "document_id",
        "sha256",
        "media_type",
        "size_bytes",
        "original_filename",
        "is_evidence",
        "deduplicated",
    }
    link = DocumentLink.objects.get(target_id=entry.id)
    assert link.is_evidence and str(link.document_id) == response.json()["document_id"]
    shown = owner_client.get(f"/api/v1/entries/{entry.id}").json()["attachments"]
    assert shown[0]["document_id"] == str(link.document_id) and shown[0]["is_evidence"] is True
    assert links.for_target("journal_entry", entry.id)[0]["state"] == "active"
