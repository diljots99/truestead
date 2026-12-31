"""T112/T113: the export is streamed, byte-identical, verifiable and excludes secrets."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import zipfile
from typing import Any

import pytest
from asgiref.sync import async_to_sync
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import AsyncClient
from rest_framework.test import APIClient

from pfm.audit.infrastructure.models import AuditRecord
from pfm.common import tenancy
from pfm.documents.application import export, extraction
from pfm.documents.infrastructure.models import Document

pytestmark = pytest.mark.django_db


def put(client: APIClient, data: bytes, name: str, **extra: Any) -> str:
    r = client.post(
        "/api/v1/documents", {"file": SimpleUploadedFile(name, data), **extra}, format="multipart"
    )
    return str(r.json()["document"]["id"])


def reauth(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("pfm.documents.api.views.recently_authenticated", lambda r: True)


def archive(client: APIClient, token: str) -> zipfile.ZipFile:
    response = client.get(f"/api/v1/document-exports/{token}")
    assert response.status_code == 200 and response["Content-Type"] == "application/zip"
    return zipfile.ZipFile(io.BytesIO(b"".join(response.streaming_content)))


def test_the_export_holds_every_active_original_byte_identical_with_a_verifiable_manifest(
    owner_client: APIClient, monkeypatch: pytest.MonkeyPatch, f09: dict[str, bytes]
) -> None:
    reauth(monkeypatch)
    names = ["receipt_en.pdf", "sheet.xlsx", "note.txt"]
    ids = {n: put(owner_client, f09[n], n) for n in names}
    for doc_id in ids.values():
        import uuid

        extraction.extract(uuid.UUID(doc_id))
    gone = put(owner_client, b"binned doc", "b.txt")
    owner_client.delete(f"/api/v1/documents/{gone}")
    from pfm.documents.infrastructure.scanner import EICAR

    owner_client.post(
        "/api/v1/documents", {"file": SimpleUploadedFile("e.txt", EICAR)}, format="multipart"
    )
    asked = owner_client.post("/api/v1/document-exports").json()
    assert asked["document_count"] == 3 and asked["approx_bytes"] > 0
    zf = archive(owner_client, asked["token"])
    members = {
        n.split("/")[-1].split("-", 1)[-1]: n for n in zf.namelist() if n.startswith("documents/")
    }
    assert set(members) == set(names)
    for n in names:
        assert zf.read(members[n]) == f09[n]
    assert {"index.json", "index.csv", "manifest.sha256"} <= set(zf.namelist())
    for line in zf.read("manifest.sha256").decode().strip().splitlines():
        digest, path = line.split("  ", 1)
        assert hashlib.sha256(zf.read(path)).hexdigest() == digest
    index = json.loads(zf.read("index.json"))
    assert {row["media_type"] for row in index} >= {"application/pdf"}
    rows = list(csv.reader(io.StringIO(zf.read("index.csv").decode())))
    assert rows[0][0] == "file" and len(rows) == 4
    everything = b"".join(zf.read(n) for n in zf.namelist()).decode("latin-1")
    assert "binned doc" not in everything and "samosa" in everything  # originals only
    assert "sealed" not in zf.read("index.json").decode().lower()
    assert "text_preview" not in zf.read("index.json").decode()
    kinds = set(
        AuditRecord.objects.filter(action__startswith="export").values_list("action", flat=True)
    )
    assert kinds == {"export_request", "export_complete"}
    done = AuditRecord.objects.get(action="export_complete")
    assert done.after["count"] == 3 and done.after["bytes"] > 0


def test_export_needs_reauth_the_owner_and_a_valid_single_user_token(
    owner_client: APIClient, member: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    put(owner_client, b"one doc", "a.txt")
    assert (
        owner_client.post("/api/v1/document-exports").json()["code"] == "reauthentication_required"
    )
    reauth(monkeypatch)
    client, _ = member
    assert client.post("/api/v1/document-exports").status_code == 403
    token = owner_client.post("/api/v1/document-exports").json()["token"]
    assert client.get(f"/api/v1/document-exports/{token}").status_code == 403
    bad = owner_client.get("/api/v1/document-exports/not-a-token")
    assert bad.status_code == 401 and bad.json()["code"] == "invalid_export_token"


def test_the_token_expires_after_ten_minutes_and_is_bound_to_one_user(
    household: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    import time
    import uuid

    from pfm.audit.application.services import AuditActor
    from pfm.identity.application.membership import Actor

    me, other = Actor(1, "owner", uuid.uuid4()), Actor(2, "owner", uuid.uuid4())
    audit = AuditActor("user", "1", "api", "")
    token = export.request_export(me, audit)["token"]
    export.check_token(me, token)
    with pytest.raises(export.BadExportToken):
        export.check_token(other, token)
    real = time.time
    monkeypatch.setattr(time, "time", lambda: real() + 11 * 60)
    with pytest.raises(export.BadExportToken):
        export.check_token(me, token)


def test_an_empty_vault_exports_an_empty_archive_and_names_are_made_safe(
    owner_client: APIClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    reauth(monkeypatch)
    empty = owner_client.post("/api/v1/document-exports").json()
    assert empty["document_count"] == 0
    assert set(archive(owner_client, empty["token"]).namelist()) == {
        "index.json",
        "index.csv",
        "manifest.sha256",
    }
    put(owner_client, b"safe me", "../../evil name?.txt")
    put(owner_client, b"no name", "???")
    zf = archive(owner_client, owner_client.post("/api/v1/document-exports").json()["token"])
    assert all(".." not in n and "?" not in n for n in zf.namelist())
    assert Document.objects.count() == 2


def test_the_export_streams_after_the_request_has_let_go_of_the_household(
    owner_client: APIClient, monkeypatch: pytest.MonkeyPatch, f09: dict[str, bytes]
) -> None:
    """A server reads the body after the middleware has cleared the household."""
    reauth(monkeypatch)
    put(owner_client, f09["note.txt"], "note.txt")
    asked = owner_client.post("/api/v1/document-exports").json()
    response = owner_client.get(f"/api/v1/document-exports/{asked['token']}")
    tenancy.deactivate_tenant()
    zf = zipfile.ZipFile(io.BytesIO(b"".join(response.streaming_content)))
    assert any(name.endswith("-note.txt") for name in zf.namelist())


def test_over_asgi_the_export_is_sent_chunk_by_chunk(
    owner_client: APIClient,
    household: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    f09: dict[str, bytes],
) -> None:
    reauth(monkeypatch)
    put(owner_client, f09["note.txt"], "note.txt")
    asked = owner_client.post("/api/v1/document-exports").json()
    client = AsyncClient()
    client.force_login(household["owner"], backend="django.contrib.auth.backends.ModelBackend")

    async def download() -> bytes:
        response = await client.get(f"/api/v1/document-exports/{asked['token']}")
        assert response.status_code == 200 and response.is_async
        return b"".join([chunk async for chunk in response.streaming_content])

    zf = zipfile.ZipFile(io.BytesIO(async_to_sync(download)()))
    assert any(name.endswith("-note.txt") for name in zf.namelist())
