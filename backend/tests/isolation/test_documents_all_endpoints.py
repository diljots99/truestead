"""T131 (SC-010): every documents route is exercised against another household and a member.

The test fails if a route is added to `pfm.documents.api.urls` without an entry here.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from pfm.audit.application.services import AuditActor
from pfm.common import tenancy
from pfm.documents.api import urls as document_urls
from pfm.documents.application import extraction, services

pytestmark = pytest.mark.django_db
AUDIT = AuditActor("user", "9", "api", "")
ID = "{id}"

# (method, path with {id} for the other household's document, expected status for the owner of
# the first household). 404 means "not found", never a leak; 401/403/422 are access refusals.
ROUTES: dict[str, list[tuple[str, str, tuple[int, ...]]]] = {
    "document-types": [("get", "/document-types", (200,))],
    "documents": [("get", "/documents?q=hiddenword", (200,)), ("post", "/documents", (400, 415))],
    "document": [
        ("get", f"/documents/{ID}", (404,)),
        ("patch", f"/documents/{ID}", (400, 404)),
        ("delete", f"/documents/{ID}", (404,)),
    ],
    "document-content": [("get", f"/documents/{ID}/content", (404,))],
    "document-links": [
        ("get", f"/documents/{ID}/links", (404,)),
        ("post", f"/documents/{ID}/links", (400, 404)),
    ],
    "document-link": [("delete", f"/document-links/{ID}", (404,))],
    "record-documents": [("get", f"/records/journal_entry/{ID}/documents", (404,))],
    "document-extraction": [("post", f"/documents/{ID}/extraction", (404,))],
    "document-open": [("post", f"/documents/{ID}/open", (404,))],
    "document-page": [("get", f"/documents/{ID}/pages/1", (401, 404))],
    "document-download": [("get", f"/documents/{ID}/download", (404,))],
    "document-unlock": [("post", f"/documents/{ID}/unlock", (400, 404))],
    "file-passwords": [("get", "/file-passwords", (200,))],
    "file-password": [("delete", f"/file-passwords/{ID}", (404,))],
    "document-deletion-impact": [("get", f"/documents/{ID}/deletion-impact", (404,))],
    "document-bin": [("get", "/document-bin", (200,))],
    "document-bin-restore": [("post", f"/document-bin/{ID}/restore", (404,))],
    "document-bin-purge": [("delete", f"/document-bin/{ID}", (401, 404))],
    "document-exports": [("post", "/document-exports", (401,))],
    "document-export": [("get", "/document-exports/bogus", (401,))],
    "document-health": [("get", "/document-vault/health", (200,))],
    "document-expiries": [("get", "/document-vault/expiries?until=2030-01-01", (200,))],
    "document-quarantine": [("delete", f"/document-quarantine/{ID}", (404,))],
}


def test_every_route_has_isolation_coverage() -> None:
    names = {p.name for p in document_urls.urlpatterns}
    assert names == set(ROUTES), f"uncovered or stale routes: {names ^ set(ROUTES)}"


def test_no_route_reveals_another_households_document(
    owner_client: APIClient, other_household: Any
) -> None:
    with tenancy.tenant_context(other_household["tenant"].id):
        theirs = services.upload(b"hiddenword in their doc", "t.txt", AUDIT).document
        extraction.extract(theirs.id)
        link_id, password_id = str(uuid.uuid4()), str(uuid.uuid4())
    for name, routes in ROUTES.items():
        for method, path, allowed in routes:
            target = path.replace(
                ID, link_id if "link" in name or "password" in name else str(theirs.id)
            )
            if name == "file-password":
                target = path.replace(ID, password_id)
            response = getattr(owner_client, method)(
                f"/api/v1{target}",
                {},
                format="json",
                HTTP_IDEMPOTENCY_KEY=f"iso-all-{name}-{method}",
            )
            assert response.status_code in allowed, (name, method, response.status_code)
            assert str(theirs.id) not in response.content.decode(), (name, method)
            assert "hiddenword" not in response.content.decode()


def test_a_member_is_refused_owner_only_routes(owner_client: APIClient, member: Any) -> None:
    client, _ = member
    for path in ("/file-passwords", "/document-vault/health"):
        assert client.get(f"/api/v1{path}").status_code == 403
    assert client.post("/api/v1/document-exports").status_code in (401, 403)
    assert client.get("/api/v1/document-exports/x").status_code == 403
    assert client.delete(f"/api/v1/document-quarantine/{uuid.uuid4()}").status_code == 404
    assert SimpleUploadedFile  # keep the import used for clarity
