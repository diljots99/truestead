"""T081/T082/T083: viewing, download, re-authentication, audit; contract and isolation."""

from __future__ import annotations

import hashlib
import io
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from rest_framework.test import APIClient

from pfm.audit.infrastructure.models import AuditRecord
from pfm.documents.infrastructure.models import Document

pytestmark = pytest.mark.django_db


def put(client: APIClient, data: bytes, name: str = "a.pdf", **extra: Any) -> str:
    r = client.post(
        "/api/v1/documents", {"file": SimpleUploadedFile(name, data), **extra}, format="multipart"
    )
    return str(r.json()["document"]["id"])


def open_(client: APIClient, doc: str) -> Any:
    return client.post(f"/api/v1/documents/{doc}/open")


def page(client: APIClient, doc: str, token: str, n: int = 1, **q: Any) -> Any:
    return client.get(f"/api/v1/documents/{doc}/pages/{n}", q, HTTP_X_VIEW_TOKEN=token)


def test_a_pdf_page_and_an_image_render_as_webp_at_the_width(
    owner_client: APIClient, f09: dict[str, bytes]
) -> None:
    for name in ("receipt_en.pdf", "receipt_en.jpg", "receipt.heic"):
        doc = put(owner_client, f09[name], name)
        opened = open_(owner_client, doc).json()
        assert opened["page_count"] == 1 and opened["token"]
        response = page(owner_client, doc, opened["token"], width=400)
        assert response.status_code == 200 and response["Content-Type"] == "image/webp"
        assert Image.open(io.BytesIO(response.content)).width == 400
        assert response["Cache-Control"] == "private, no-store"
        assert response["X-Content-Type-Options"] == "nosniff"


def test_exif_orientation_applies_to_the_rendering_not_the_stored_bytes(
    owner_client: APIClient, f09: dict[str, bytes]
) -> None:
    data = f09["receipt_en_photo.jpg"]  # stored rotated, EXIF says rotate back to landscape
    doc = put(owner_client, data, "p.jpg")
    token = open_(owner_client, doc).json()["token"]
    shown = Image.open(io.BytesIO(page(owner_client, doc, token, width=900).content))
    assert shown.width > shown.height
    assert Image.open(io.BytesIO(data)).height > Image.open(io.BytesIO(data)).width
    assert owner_client.get(f"/api/v1/documents/{doc}/download").content == data


def test_widths_are_clamped_and_pages_out_of_range_are_not_found(
    owner_client: APIClient, f09: dict[str, bytes]
) -> None:
    doc = put(owner_client, f09["receipt_en.pdf"])
    token = open_(owner_client, doc).json()["token"]
    assert Image.open(io.BytesIO(page(owner_client, doc, token, width=50).content)).width == 200
    assert Image.open(io.BytesIO(page(owner_client, doc, token, width=9999).content)).width == 2400
    assert page(owner_client, doc, token, 2).status_code == 404
    img = put(owner_client, f09["receipt_en.png"], "r.png")
    token2 = open_(owner_client, img).json()["token"]
    assert page(owner_client, img, token2, 2).status_code == 404


def test_spreadsheets_are_not_viewable_but_download_works(
    owner_client: APIClient, f09: dict[str, bytes]
) -> None:
    doc = put(owner_client, f09["sheet.xlsx"], "s.xlsx")
    refused = open_(owner_client, doc)
    assert refused.status_code == 415 and refused.json()["code"] == "not_viewable_in_app"
    assert owner_client.get(f"/api/v1/documents/{doc}/download").content == f09["sheet.xlsx"]


def test_download_is_the_original_with_safe_headers_and_audited(
    owner_client: APIClient, f09: dict[str, bytes]
) -> None:
    for name in ("receipt_en.pdf", "sheet.xls", "letter.docx", "mail.eml", "receipt.heic"):
        doc = put(owner_client, f09[name], name)
        response = owner_client.get(f"/api/v1/documents/{doc}/download")
        assert hashlib.sha256(response.content).hexdigest() == hashlib.sha256(f09[name]).hexdigest()
        assert response["Content-Disposition"].startswith("attachment")
        assert response["X-Content-Type-Options"] == "nosniff"
        assert AuditRecord.objects.filter(action="download", object_id=doc).count() == 1


def test_sensitive_documents_need_recent_reauthentication(
    owner_client: APIClient, monkeypatch: pytest.MonkeyPatch, f09: dict[str, bytes]
) -> None:
    doc = put(owner_client, f09["receipt_en.pdf"], doc_type="identity_document")
    for url, method in (
        (f"/api/v1/documents/{doc}/open", "post"),
        (f"/api/v1/documents/{doc}/download", "get"),
    ):
        denied = getattr(owner_client, method)(url)
        assert denied.status_code == 401 and denied.json()["code"] == "reauthentication_required"
    assert not AuditRecord.objects.filter(action__in=["open", "download"]).exists()
    monkeypatch.setattr("pfm.documents.api.views.recently_authenticated", lambda r: True)
    assert open_(owner_client, doc).status_code == 200
    assert owner_client.get(f"/api/v1/documents/{doc}/download").status_code == 200


def test_locked_documents_cannot_be_opened_or_rendered(
    owner_client: APIClient, f09: dict[str, bytes]
) -> None:
    doc = put(owner_client, f09["locked.pdf"])
    locked = open_(owner_client, doc)
    assert locked.status_code == 409 and locked.json()["code"] == "document_locked"
    assert owner_client.get(f"/api/v1/documents/{doc}/download").status_code == 200


def test_a_members_open_and_download_are_audited(
    owner_client: APIClient, member: Any, f09: dict[str, bytes]
) -> None:
    client, _ = member
    doc = put(client, f09["receipt_en.pdf"])
    open_(client, doc)
    client.get(f"/api/v1/documents/{doc}/download")
    assert AuditRecord.objects.filter(object_id=doc, action__in=["open", "download"]).count() == 2
    assert AuditRecord.objects.get(object_id=doc, action="open").after["filename"] == "a***.pdf"


def test_tokens_cannot_be_borrowed(
    owner_client: APIClient, member: Any, f09: dict[str, bytes]
) -> None:
    client, _ = member
    doc = put(owner_client, f09["receipt_en.pdf"])
    token = open_(owner_client, doc).json()["token"]
    assert page(owner_client, doc, "").status_code == 401
    assert page(client, doc, token).status_code in (401, 404)  # a stolen token for another user
    assert open_(client, doc).status_code == 404


def test_a_damaged_image_cannot_be_shown(owner_client: APIClient) -> None:
    doc = put(owner_client, b"\xff\xd8\xff\xe0 broken image", "x.jpg")
    token = open_(owner_client, doc).json()["token"]
    assert page(owner_client, doc, token).status_code == 415


def test_other_households_documents_are_not_found(
    owner_client: APIClient, other_household: Any
) -> None:
    import uuid

    from pfm.audit.application.services import AuditActor
    from pfm.common import tenancy
    from pfm.documents.application import services

    with tenancy.tenant_context(other_household["tenant"].id):
        theirs = services.upload(
            b"%PDF-1.7\nt", "t.pdf", AuditActor("user", "9", "api", "")
        ).document
    for url in (
        f"/api/v1/documents/{theirs.id}/download",
        f"/api/v1/documents/{theirs.id}/pages/1",
    ):
        assert owner_client.get(url, HTTP_X_VIEW_TOKEN="x").status_code in (401, 404)
    assert open_(owner_client, str(theirs.id)).status_code == 404
    assert Document.objects.filter(id=uuid.UUID(str(theirs.id))).count() == 0
