"""T046: quickstart Scenario 1 and SC-001, SC-002, SC-006 (scaled for the suite).

The task describes a 500-document round trip; set F09_ROUNDTRIP=500 to run that size.
"""

from __future__ import annotations

import hashlib
import os
import time
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from pfm.documents.infrastructure.models import Document

pytestmark = pytest.mark.django_db
COUNT = int(os.environ.get("F09_ROUNDTRIP", "60"))


def test_scenario_1_three_formats_round_trip_and_a_repeat_is_a_duplicate(
    owner_client: Any, f09: dict[str, bytes]
) -> None:
    ids = {}
    for name in ("receipt_en.pdf", "receipt_en.png", "sheet.xlsx"):
        r = owner_client.post(
            "/api/v1/documents", {"file": SimpleUploadedFile(name, f09[name])}, format="multipart"
        )
        assert r.status_code == 201
        ids[name] = r.json()["document"]["id"]
    for name, doc in ids.items():
        got = owner_client.get(f"/api/v1/documents/{doc}/download").content
        assert got == f09[name]
    again = owner_client.post(
        "/api/v1/documents",
        {"file": SimpleUploadedFile("again.pdf", f09["receipt_en.pdf"])},
        format="multipart",
    )
    assert again.status_code == 200 and again.json()["deduplicated"] is True
    assert Document.objects.filter(lifecycle="active").count() == 3


def test_sc001_and_sc002_many_documents_are_byte_identical_and_never_merged(
    owner_client: Any,
) -> None:
    sent: dict[str, bytes] = {}
    for i in range(COUNT):
        data = f"document number {i} ".encode() * (3 + i % 7)
        r = owner_client.post(
            "/api/v1/documents", {"file": SimpleUploadedFile(f"{i}.txt", data)}, format="multipart"
        )
        assert r.status_code == 201
        sent[r.json()["document"]["id"]] = data
    assert Document.objects.filter(lifecycle="active").count() == COUNT  # none merged
    for doc, data in sent.items():
        got = owner_client.get(f"/api/v1/documents/{doc}/download").content
        assert hashlib.sha256(got).hexdigest() == hashlib.sha256(data).hexdigest()


def test_sc006_twenty_statement_sized_files_store_well_inside_a_minute(owner_client: Any) -> None:
    started = time.perf_counter()
    for i in range(20):
        body = b"%PDF-1.7\n" + (f"statement {i} ".encode() * 20000)  # about 240 KB each
        r = owner_client.post(
            "/api/v1/documents",
            {"file": SimpleUploadedFile(f"s{i}.pdf", body)},
            format="multipart",
        )
        assert r.status_code == 201
    assert time.perf_counter() - started < 60
