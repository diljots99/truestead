"""T132 (FR-034): the vault works with every network connection except loopback blocked."""

from __future__ import annotations

import socket
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from pfm.documents.application import extraction
from pfm.documents.infrastructure import backup
from pfm.documents.infrastructure.storage import MemoryObjectStore
from tests.integration.documents.test_backup import FakeTools

pytestmark = pytest.mark.django_db


def test_every_operation_works_with_outbound_connections_blocked(
    owner_client: Any, monkeypatch: pytest.MonkeyPatch, f09: dict[str, bytes]
) -> None:
    attempted: list[Any] = []
    real_connect = socket.socket.connect

    def guarded(self: socket.socket, address: Any) -> Any:
        host = address[0] if isinstance(address, tuple) else address
        if host not in ("127.0.0.1", "::1", "localhost"):
            attempted.append(address)
            raise OSError("outbound connections are blocked in this test")
        return real_connect(self, address)

    monkeypatch.setattr(socket.socket, "connect", guarded)
    import uuid

    def put(data: bytes, name: str) -> str:
        r = owner_client.post(
            "/api/v1/documents", {"file": SimpleUploadedFile(name, data)}, format="multipart"
        )
        assert r.status_code == 201, r.content
        return str(r.json()["document"]["id"])

    doc = put(f09["receipt_en.pdf"], "r.pdf")
    extraction.extract(uuid.UUID(doc))
    assert owner_client.get("/api/v1/documents", {"q": "samosa"}).json()["results"]
    token = owner_client.post(f"/api/v1/documents/{doc}/open").json()["token"]
    assert (
        owner_client.get(f"/api/v1/documents/{doc}/pages/1", HTTP_X_VIEW_TOKEN=token).status_code
        == 200
    )
    locked = put(f09["locked.pdf"], "l.pdf")
    assert (
        owner_client.post(
            f"/api/v1/documents/{locked}/unlock", {"password": "test-password-only"}, format="json"
        ).status_code
        == 200
    )
    monkeypatch.setattr("pfm.documents.api.views.recently_authenticated", lambda r: True)
    asked = owner_client.post("/api/v1/document-exports").json()
    assert b"".join(
        owner_client.get(f"/api/v1/document-exports/{asked['token']}").streaming_content
    )
    backup.set_remote(MemoryObjectStore())
    backup.set_tools(FakeTools())
    try:
        assert backup.run_backup().status == "succeeded"
    finally:
        backup.set_remote(None)
        backup.set_tools(None)
    assert attempted == []
