"""T091/T092: unlock grants, saved passwords, auto-unlock, rate limit; contract and schema scan."""

from __future__ import annotations

import io
from typing import Any

import pytest
import yaml
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import DatabaseError, connection, transaction
from rest_framework.test import APIClient

from pfm.audit.infrastructure.models import AuditRecord
from pfm.documents.application import extraction
from pfm.documents.infrastructure import recognizer as rc
from pfm.documents.infrastructure.models import Document, DocumentText, SavedFilePassword

pytestmark = pytest.mark.django_db
PASSWORD = "test-password-only"


@pytest.fixture(autouse=True)
def clean_cache() -> Any:
    cache.clear()
    yield
    cache.clear()


def put(client: APIClient, data: bytes, name: str = "s.pdf", **extra: Any) -> dict[str, Any]:
    r = client.post(
        "/api/v1/documents", {"file": SimpleUploadedFile(name, data), **extra}, format="multipart"
    )
    return r.json()["document"]  # type: ignore[no-any-return]


def unlock(client: APIClient, doc: str, password: str, **extra: Any) -> Any:
    return client.post(
        f"/api/v1/documents/{doc}/unlock", {"password": password, **extra}, format="json"
    )


def run_extraction(doc: str) -> DocumentText:
    import uuid

    return extraction.extract(uuid.UUID(doc))


def test_a_locked_pdf_is_stored_as_received_and_marked_locked(
    owner_client: APIClient, f09: dict[str, bytes]
) -> None:
    doc = put(owner_client, f09["locked.pdf"])
    assert doc["is_locked"] is True and doc["extraction_status"] == "locked"
    import hashlib

    assert doc["sha256"] == hashlib.sha256(f09["locked.pdf"]).hexdigest()
    assert run_extraction(doc["id"]).status == "locked"


def test_a_wrong_password_stores_nothing_but_an_audit_record_and_ten_wrong_get_429(
    owner_client: APIClient, f09: dict[str, bytes]
) -> None:
    doc = put(owner_client, f09["locked.pdf"])["id"]
    for _ in range(10):
        wrong = unlock(owner_client, doc, "nope")
        assert wrong.status_code == 422 and wrong.json()["code"] == "wrong_password"
    assert AuditRecord.objects.filter(action="unlock_failed").count() == 10
    assert unlock(owner_client, doc, PASSWORD).status_code == 429


def test_a_right_password_unlocks_for_viewing_and_search_while_the_original_stays_protected(
    owner_client: APIClient, f09: dict[str, bytes]
) -> None:
    doc = put(owner_client, f09["locked.pdf"])["id"]
    assert owner_client.post(f"/api/v1/documents/{doc}/open").status_code == 409
    ok = unlock(owner_client, doc, PASSWORD)
    assert ok.status_code == 200
    assert run_extraction(doc).status == "done"
    found = owner_client.get("/api/v1/documents", {"q": "statement"}).json()["results"]
    assert [d["id"] for d in found] == [doc]
    token = owner_client.post(f"/api/v1/documents/{doc}/open").json()["token"]
    page = owner_client.get(f"/api/v1/documents/{doc}/pages/1", HTTP_X_VIEW_TOKEN=token)
    assert page.status_code == 200
    assert owner_client.get(f"/api/v1/documents/{doc}/download").content == f09["locked.pdf"]
    assert PASSWORD not in str(ok.json())
    assert (
        unlock(
            owner_client, put(owner_client, f09["receipt_en.pdf"], "r.pdf")["id"], PASSWORD
        ).json()["code"]
        == "not_locked"
    )


def test_locked_workbooks_are_read_through_the_grant(
    owner_client: APIClient, f09: dict[str, bytes]
) -> None:
    doc = put(owner_client, f09["locked.xlsx"], "l.xlsx")
    assert doc["is_locked"] is True
    unlock(owner_client, doc["id"], PASSWORD)
    assert run_extraction(doc["id"]).status == "done"


def test_remember_saves_a_wrapped_secret_scoped_to_issuer_and_type(
    owner_client: APIClient, f09: dict[str, bytes]
) -> None:
    doc = put(owner_client, f09["locked.pdf"])["id"]
    remember = {"issuer_name": "Chai Bank!", "doc_type": "bank_statement", "label": "Mine"}
    assert unlock(owner_client, doc, PASSWORD, remember=remember).status_code == 200
    saved = SavedFilePassword.objects.get()
    assert PASSWORD.encode() not in bytes(saved.wrapped_secret)
    listed = owner_client.get("/api/v1/file-passwords").json()
    assert listed == [
        {
            "id": str(saved.id),
            "issuer_name": "chai bank",
            "doc_type": "bank_statement",
            "label": "Mine",
            "last_success_at": listed[0]["last_success_at"],
            "created_at": listed[0]["created_at"],
        }
    ]
    assert PASSWORD not in str(listed)


def test_remember_needs_a_scope_and_is_limited_to_five_per_scope(
    owner_client: APIClient, f09: dict[str, bytes]
) -> None:
    doc = put(owner_client, f09["locked.pdf"])["id"]
    bad = unlock(
        owner_client,
        doc,
        PASSWORD,
        remember={"issuer_name": "!!!", "doc_type": "bank_statement", "label": "x"},
    )
    assert bad.status_code == 422 and bad.json()["code"] == "remember_needs_issuer_and_type"
    scope = {"issuer_name": "Chai Bank", "doc_type": "bank_statement"}
    for n in range(5):
        assert (
            unlock(owner_client, doc, PASSWORD, remember={**scope, "label": f"L{n}"}).status_code
            == 200
        )
    sixth = unlock(owner_client, doc, PASSWORD, remember={**scope, "label": "L5"})
    assert sixth.status_code == 422 and sixth.json()["code"] == "too_many_saved_passwords"
    again = unlock(owner_client, doc, PASSWORD, remember={**scope, "label": "L0"})
    assert again.status_code == 200  # re-saving an existing label is allowed
    with (
        pytest.raises(DatabaseError, match="limit"),
        transaction.atomic(),
        connection.cursor() as c,
    ):
        c.execute(
            "INSERT INTO saved_file_password (id, tenant_id, issuer_key, doc_type, label, "
            "wrapped_secret, created_at, created_by) SELECT gen_random_uuid(), tenant_id, "
            "issuer_key, doc_type, 'extra', wrapped_secret, now(), '1' FROM saved_file_password "
            "LIMIT 1"
        )


def test_the_next_upload_with_the_same_issuer_and_type_unlocks_automatically(
    owner_client: APIClient, f09: dict[str, bytes]
) -> None:
    first = put(owner_client, f09["locked.pdf"])["id"]
    scope = {"issuer_name": "Chai Bank", "doc_type": "bank_statement", "label": "Mine"}
    unlock(owner_client, first, PASSWORD, remember=scope)
    cache.clear()  # the 30-minute grant is gone; only the saved password remains
    second_bytes = f09["locked.pdf"] + b"\n%% a different file"
    second = put(
        owner_client, second_bytes, "s2.pdf", doc_type="bank_statement", issuer_name="Chai Bank"
    )
    assert second["is_locked"] is True
    assert AuditRecord.objects.filter(action="auto_unlock").exists()
    assert run_extraction(second["id"]).status in ("done", "failed")


def test_without_a_known_scope_it_stays_locked_until_details_are_confirmed(
    owner_client: APIClient, f09: dict[str, bytes]
) -> None:
    first = put(owner_client, f09["locked.pdf"])["id"]
    unlock(
        owner_client,
        first,
        PASSWORD,
        remember={"issuer_name": "Chai Bank", "doc_type": "bank_statement", "label": "Mine"},
    )
    cache.clear()
    second = put(owner_client, f09["locked.pdf"] + b"\n%% two", "s2.pdf")
    assert run_extraction(second["id"]).status == "locked"
    detail = owner_client.get(f"/api/v1/documents/{second['id']}").json()
    owner_client.patch(
        f"/api/v1/documents/{second['id']}",
        {
            "details_version": detail["details_version"],
            "doc_type": "bank_statement",
            "issuer_name": "Chai Bank",
        },
        format="json",
    )
    assert AuditRecord.objects.filter(action="auto_unlock", object_id=second["id"]).exists()


def test_a_wrong_saved_password_is_audited_and_the_file_stays_locked(
    owner_client: APIClient, f09: dict[str, bytes]
) -> None:
    from pfm.documents.application import keys, passwords

    doc = put(owner_client, f09["locked.pdf"], doc_type="bank_statement", issuer_name="Other Bank")
    SavedFilePassword.objects.create(
        issuer_key="other bank",
        doc_type="bank_statement",
        label="Old",
        wrapped_secret=keys.wrap(b"wrong", passwords.SECRET_PURPOSE),
        created_by="1",
    )
    assert run_extraction(doc["id"]).status == "locked"
    assert AuditRecord.objects.filter(action="auto_unlock_failed").exists()


def test_removing_a_saved_password_deletes_it(
    owner_client: APIClient, member: Any, f09: dict[str, bytes]
) -> None:
    doc = put(owner_client, f09["locked.pdf"])["id"]
    unlock(
        owner_client,
        doc,
        PASSWORD,
        remember={"issuer_name": "Chai Bank", "doc_type": "bank_statement", "label": "Mine"},
    )
    saved = SavedFilePassword.objects.get()
    client, _ = member
    assert client.get("/api/v1/file-passwords").status_code == 403
    assert client.delete(f"/api/v1/file-passwords/{saved.id}").status_code == 403
    assert owner_client.delete(f"/api/v1/file-passwords/{saved.id}").status_code == 204
    assert owner_client.delete(f"/api/v1/file-passwords/{saved.id}").status_code == 404
    assert not SavedFilePassword.objects.exists()
    assert AuditRecord.objects.filter(action="remove_password").exists()


def test_extraction_retry_refuses_a_locked_file(
    owner_client: APIClient, f09: dict[str, bytes]
) -> None:
    doc = put(owner_client, f09["locked.pdf"])["id"]
    r = owner_client.post(
        f"/api/v1/documents/{doc}/extraction", HTTP_IDEMPOTENCY_KEY="retry-key-001"
    )
    assert r.status_code == 409 and r.json()["code"] == "document_locked"
    unlock(owner_client, doc, PASSWORD)
    r = owner_client.post(
        f"/api/v1/documents/{doc}/extraction", HTTP_IDEMPOTENCY_KEY="retry-key-002"
    )
    assert r.status_code == 202


def test_the_password_appears_in_no_audit_record_response_or_column(
    owner_client: APIClient, f09: dict[str, bytes]
) -> None:
    doc = put(owner_client, f09["locked.pdf"])["id"]
    responses = [
        unlock(
            owner_client,
            doc,
            PASSWORD,
            remember={"issuer_name": "Chai Bank", "doc_type": "bank_statement", "label": "Mine"},
        ),
        owner_client.get(f"/api/v1/documents/{doc}"),
        owner_client.get("/api/v1/file-passwords"),
    ]
    assert all(PASSWORD not in r.content.decode() for r in responses)
    assert all(PASSWORD not in str(a.before) + str(a.after) for a in AuditRecord.objects.all())
    with connection.cursor() as c:
        c.execute(
            "SELECT count(*) FROM saved_file_password WHERE wrapped_secret::text LIKE %s",
            [f"%{PASSWORD}%"],
        )
        assert c.fetchone()[0] == 0
    assert not any(PASSWORD in str(v) for v in Document.objects.values())


def test_contract_has_no_password_field_in_any_response_and_no_credential_fields() -> None:
    from django.conf import settings

    spec = yaml.safe_load(
        (settings.BASE_DIR.parent / "specs/003-document-vault/contracts/openapi.yaml").read_text(
            encoding="utf-8"
        )
    )
    forbidden = ("otp", "pin", "cvv", "netbanking", "net_banking", "credential")
    for name, schema in spec["components"]["schemas"].items():
        for prop, definition in (schema.get("properties") or {}).items():
            lowered = prop.lower()
            assert not any(word == lowered or lowered.startswith(word + "_") for word in forbidden)
            if "password" in lowered:
                assert name == "UnlockRequest" and definition.get("writeOnly") is True
    for path in spec["paths"].values():
        for op in path.values():
            if not isinstance(op, dict):
                continue
            for resp in (op.get("responses") or {}).values():
                for media in (
                    (resp.get("content") or {}) if isinstance(resp, dict) else {}
                ).values():
                    assert "'password':" not in str(media).lower()
    assert io and rc  # keep imports used
