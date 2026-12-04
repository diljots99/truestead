"""T032: the US1 endpoints behave as contracts/openapi.yaml says (shapes and problem codes)."""

from __future__ import annotations

from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from pfm.documents.infrastructure.models import Document
from pfm.documents.infrastructure.scanner import EICAR, FakeScanner, set_scanner

pytestmark = pytest.mark.django_db
PDF = b"%PDF-1.7\nreceipt body"
SUMMARY_KEYS = {
    "id",
    "original_filename",
    "media_type",
    "size_bytes",
    "page_count",
    "lifecycle",
    "doc_type",
    "document_date",
    "issuer_name",
    "is_sensitive",
    "is_locked",
    "expires_on",
    "renew_by",
    "tags",
    "extraction_status",
    "is_latest_version",
    "link_count",
    "uploaded_at",
    "purge_after",
}


def post(client: APIClient, data: bytes = PDF, name: str = "a.pdf", **extra: Any) -> Any:
    return client.post(
        "/api/v1/documents",
        {"file": SimpleUploadedFile(name, data), **extra},
        format="multipart",
    )


def test_upload_returns_201_with_the_contract_shape(owner_client: APIClient) -> None:
    response = post(owner_client)
    body = response.json()
    assert response.status_code == 201
    assert body["deduplicated"] is False and body["filename_recorded"] is False
    document = body["document"]
    assert set(document) >= SUMMARY_KEYS
    assert document["lifecycle"] == "active" and document["doc_type"] is None
    assert len(document["sha256"]) == 64 and document["details_version"] == 1
    assert document["extraction_status"] == "pending"


def test_a_duplicate_returns_200_and_the_existing_document(owner_client: APIClient) -> None:
    first = post(owner_client).json()["document"]
    response = post(owner_client, name="copy.pdf")
    assert response.status_code == 200
    assert response.json()["deduplicated"] is True and response.json()["filename_recorded"] is True
    assert response.json()["document"]["id"] == first["id"]


def test_problem_codes(owner_client: APIClient, settings: Any) -> None:
    bad = post(owner_client, b"MZ\x90\x00 nope")
    assert bad.status_code == 415 and bad.json()["code"] == "unsupported_media_type"
    settings.DOCUMENT_MAX_BYTES = 10
    big = post(owner_client)
    assert big.status_code == 413 and big.json()["code"] == "file_too_large"
    settings.DOCUMENT_MAX_BYTES = 50 * 1024 * 1024
    infected = post(owner_client, PDF + EICAR)
    assert infected.status_code == 422 and infected.json()["code"] == "file_quarantined"
    set_scanner(FakeScanner(down=True))
    down = post(owner_client, PDF + b"2")
    assert down.status_code == 503 and down.json()["code"] == "scanner_unavailable"
    assert Document.objects.filter(lifecycle="active").count() == 0


def test_unknown_and_missing_fields_are_refused(owner_client: APIClient) -> None:
    unknown = post(owner_client, password="hunter2")
    assert unknown.status_code == 400
    assert owner_client.post("/api/v1/documents", {}, format="multipart").status_code == 400


def test_upload_accepts_optional_confirmed_details(owner_client: APIClient) -> None:
    response = post(
        owner_client,
        doc_type="receipt",
        document_date="2026-04-02",
        issuer_name="Chai Corner",
        tags=["tea"],
        notes="paid in cash",
    )
    document = response.json()["document"]
    assert response.status_code == 201
    assert (document["doc_type"], document["document_date"], document["tags"]) == (
        "receipt",
        "2026-04-02",
        ["tea"],
    )
    assert post(owner_client, PDF + b"x", doc_type="nope").status_code == 422


def test_detail_get_patch_and_conflicts(owner_client: APIClient) -> None:
    document = post(owner_client).json()["document"]
    url = f"/api/v1/documents/{document['id']}"
    assert owner_client.get(url).json()["sha256"] == document["sha256"]
    patched = owner_client.patch(
        url,
        {"details_version": 1, "doc_type": "identity_document", "tags": ["Id"]},
        format="json",
    )
    assert patched.status_code == 200
    assert patched.json()["is_sensitive"] is True  # defaulted from the type
    assert patched.json()["details_version"] == 2
    stale = owner_client.patch(url, {"details_version": 1, "notes": "x"}, format="json")
    assert stale.status_code == 409 and stale.json()["code"] == "version_conflict"
    bad = owner_client.patch(url, {"details_version": 2, "doc_type": "nope"}, format="json")
    assert bad.status_code == 422
    extra = owner_client.patch(url, {"details_version": 2, "sha256": "x"}, format="json")
    assert extra.status_code == 400  # the file's identity can never be patched
    assert (
        owner_client.get(f"/api/v1/documents/{'0' * 8}-0000-0000-0000-{'0' * 12}").status_code
        == 404
    )


def test_the_type_list(owner_client: APIClient) -> None:
    types = owner_client.get("/api/v1/document-types").json()
    assert len(types) == 21
    assert {"code", "label", "group", "sensitive_default", "has_expiry"} == set(types[0])


def test_the_list_is_newest_first_and_paged(owner_client: APIClient) -> None:
    ids = []
    for i, date in enumerate(["2026-01-01", "2026-03-01", None]):
        extra = {"document_date": date} if date else {}
        ids.append(post(owner_client, PDF + str(i).encode(), **extra).json()["document"]["id"])
    first = owner_client.get("/api/v1/documents?page_size=2").json()
    assert [d["id"] for d in first["results"]] == [ids[1], ids[0]]  # newest document date first
    assert first["next_cursor"]
    second = owner_client.get(f"/api/v1/documents?page_size=2&cursor={first['next_cursor']}").json()
    assert [d["id"] for d in second["results"]] == [ids[2]] and second["next_cursor"] is None
    assert owner_client.get("/api/v1/documents?cursor=junk").status_code == 422
    assert owner_client.get("/api/v1/documents?cursor=" + "eyJvIjogLTF9").status_code == 422
    assert owner_client.get("/api/v1/documents?bogus=1").status_code == 400


def test_list_filters(owner_client: APIClient) -> None:
    a = post(
        owner_client,
        PDF + b"a",
        doc_type="receipt",
        issuer_name="Chai Corner",
        document_date="2026-02-01",
        tags=["tea"],
    ).json()["document"]["id"]
    b = post(owner_client, PDF + b"b").json()["document"]["id"]

    def ids(query: str) -> set[str]:
        return {d["id"] for d in owner_client.get(f"/api/v1/documents?{query}").json()["results"]}

    assert ids("doc_type=receipt") == {a}
    assert ids("issuer=chai%20corner!") == {a}
    assert ids("needs_details=true") == {b}
    assert ids("date_from=2026-01-15&date_to=2026-03-01") == {a}
    assert ids("tag=Tea") == {a}
    assert ids("is_sensitive=false") == {a, b} and ids("is_sensitive=true") == set()
    assert ids("is_locked=true") == set()
    assert ids("linked_to_type=person") == set()
    assert ids("expiring_before=2030-01-01") == set()


def test_quarantine_list_and_dismiss(owner_client: APIClient, member: Any) -> None:
    post(owner_client, PDF + EICAR)
    row = Document.objects.get(lifecycle="quarantined")
    listed = owner_client.get("/api/v1/documents?lifecycle=quarantined").json()["results"]
    assert [d["id"] for d in listed] == [str(row.id)]
    client, _ = member
    assert client.get("/api/v1/documents?lifecycle=quarantined").json()["results"] == []
    assert client.delete(f"/api/v1/document-quarantine/{row.id}").status_code == 404
    assert owner_client.delete(f"/api/v1/document-quarantine/{row.id}").status_code == 204
    row.refresh_from_db()
    assert row.lifecycle == "purged" and row.purged_at is not None  # a tombstone, never deleted
    assert owner_client.delete(f"/api/v1/document-quarantine/{row.id}").status_code == 404


def test_the_f01_download_url_still_works(owner_client: APIClient) -> None:
    document = post(owner_client).json()["document"]
    response = owner_client.get(f"/api/v1/documents/{document['id']}/content")
    assert response.status_code == 200 and response.content == PDF
    assert response["Content-Disposition"].startswith("attachment")
    assert response["X-Content-Type-Options"] == "nosniff"
