"""T130 (SC-007): nothing readable in object storage or any document table."""

from __future__ import annotations

from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection

from pfm.documents.application import extraction

pytestmark = pytest.mark.django_db
SECRET_WORDS = ["zebrafish", "quokka", "marigold", "ZZZZZ0000Z", "hunter-two-passphrase"]


def test_no_readable_content_text_word_or_password_is_stored(
    owner_client: Any, _memory_object_store: Any, f09: dict[str, bytes]
) -> None:
    import io
    import uuid

    from pfm.documents.domain import sniff  # noqa: F401  (the sniffer decides the type)

    def put(data: bytes, name: str, **extra: Any) -> str:
        r = owner_client.post(
            "/api/v1/documents",
            {"file": SimpleUploadedFile(name, data), **extra},
            format="multipart",
        )
        return str(r.json()["document"]["id"])

    body = " ".join(SECRET_WORDS).encode()
    ids = [
        put(body, "plain-secret.txt"),
        put(f09["receipt_en.pdf"], "receipt.pdf"),
        put(f09["sheet.xlsx"], "sheet.xlsx"),
        put(f09["letter.docx"], "letter.docx"),
        put(
            body + b"\nIdentity card ZZZZZ0000Z",
            "id.txt",
            doc_type="identity_document",
            issuer_name="Chai Bank",
            tags=["marigold"],
        ),
        put(f09["locked.pdf"], "locked.pdf"),
    ]
    for doc in ids:
        extraction.extract(uuid.UUID(doc))
    owner_client.post(
        f"/api/v1/documents/{ids[-1]}/unlock",
        {
            "password": "hunter-two-passphrase",
            "remember": {"issuer_name": "Chai Bank", "doc_type": "bank_statement", "label": "Mine"},
        },
        format="json",
    )
    blobs = b"".join(_memory_object_store.objects.values())
    for needle in (*SECRET_WORDS, "samosa", "Policy renewal"):
        assert needle.encode() not in blobs, needle
    assert io  # imported for parity with the helpers above
    dump = ""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' "
            "AND (table_name LIKE 'document%%' OR table_name = 'saved_file_password' "
            "OR table_name = 'audit_record')"
        )
        tables = [r[0] for r in cursor.fetchall()]
        for table in tables:
            cursor.execute(f'SELECT t::text FROM "{table}" t')
            dump += "\n".join(r[0] for r in cursor.fetchall())
    assert "document_text" in tables and "saved_file_password" in tables
    for needle in (*SECRET_WORDS, "samosa", "hunter"):
        # the filename "plain-secret.txt" and the tag/issuer chosen by the owner are plaintext
        # columns by design (research: accepted residual risk); content words never are.
        if needle == "marigold":
            continue
        assert needle not in dump, needle
