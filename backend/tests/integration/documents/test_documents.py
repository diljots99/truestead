"""T083: document storage: de-duplication, encryption round trip, sniffing, size limit."""

from __future__ import annotations

import hashlib
from typing import Any

import pytest
from cryptography.exceptions import InvalidTag
from django.test import override_settings

from pfm.audit.application.services import AuditActor
from pfm.common import tenancy
from pfm.documents.application import keys, services
from pfm.documents.infrastructure.models import Document

pytestmark = pytest.mark.django_db
PDF = b"%PDF-1.7\n" + b"receipt body " * 50
AUDIT = AuditActor("user", "1", "api", "")


def test_upload_stores_encrypted_bytes_and_reads_them_back_unaltered(
    household: Any, _memory_object_store: Any
) -> None:
    stored = services.upload(PDF, "receipt.pdf", AUDIT)
    document = stored.document
    assert stored.deduplicated is False
    assert document.sha256 == hashlib.sha256(PDF).hexdigest()
    assert document.media_type == "application/pdf"
    assert document.size_bytes == len(PDF)
    kept = _memory_object_store.objects[document.storage_key]
    assert PDF not in kept and b"receipt body" not in kept  # nothing readable at rest
    assert services.read(document) == PDF  # byte for byte


def test_the_same_file_twice_is_stored_once(household: Any, _memory_object_store: Any) -> None:
    first = services.upload(PDF, "a.pdf", AUDIT)
    second = services.upload(PDF, "renamed.pdf", AUDIT)
    assert second.deduplicated is True
    assert second.document.id == first.document.id
    assert Document.objects.count() == 1
    assert len(_memory_object_store.objects) == 1


def test_adding_a_file_again_puts_back_a_lost_object(
    household: Any, _memory_object_store: Any
) -> None:
    first = services.upload(PDF, "a.pdf", AUDIT)
    _memory_object_store.objects.clear()  # a memory store lost on restart
    again = services.upload(PDF, "a.pdf", AUDIT)
    assert again.deduplicated is True and again.document.id == first.document.id
    assert services.read(first.document) == PDF
    kept = dict(_memory_object_store.objects)
    services.upload(PDF, "b.pdf", AUDIT)  # nothing lost: the object is left as it was
    assert _memory_object_store.objects == kept


def test_the_same_file_in_two_households_is_kept_separately(
    household: Any, other_household: Any, _memory_object_store: Any
) -> None:
    mine = services.upload(PDF, "a.pdf", AUDIT).document
    with tenancy.tenant_context(other_household["tenant"].id):
        theirs = services.upload(PDF, "a.pdf", AUDIT).document
        assert Document.objects.count() == 1
        assert services.read(theirs) == PDF
    assert mine.id != theirs.id
    assert mine.storage_key != theirs.storage_key
    assert bytes(mine.wrapped_data_key) != bytes(theirs.wrapped_data_key)


def test_a_file_can_not_be_read_with_another_households_key(
    household: Any, other_household: Any
) -> None:
    mine = services.upload(PDF, "a.pdf", AUDIT).document
    with tenancy.tenant_context(other_household["tenant"].id):
        with pytest.raises(InvalidTag):  # the key was wrapped for another household
            keys.unwrap(bytes(mine.wrapped_data_key), services.KEY_PURPOSE)


def test_files_are_checked_by_content_not_extension(household: Any) -> None:
    with pytest.raises(services.UnsupportedFileType):
        services.upload(b"MZ\x90\x00 not a document", "invoice.pdf", AUDIT)
    assert Document.objects.count() == 0


def test_the_size_limit_is_25_mb(household: Any) -> None:
    with override_settings(DOCUMENT_MAX_BYTES=100):
        with pytest.raises(services.FileTooLarge):
            services.upload(PDF, "big.pdf", AUDIT)
        small = b"%PDF-" + b"x" * 90
        assert services.upload(small, "ok.pdf", AUDIT).document.size_bytes == 95


def test_a_missing_document_is_not_found(household: Any) -> None:
    import uuid

    from pfm.common.problems import NotVisible

    with pytest.raises(NotVisible):
        services.get_document(uuid.uuid4())
    assert "application/pdf" in services.media_types()


def test_wrapped_secrets_are_bound_to_their_purpose(household: Any) -> None:
    secret = keys.new_secret_key()
    wrapped = keys.wrap(secret, "account-number")
    assert keys.unwrap(wrapped, "account-number") == secret
    with pytest.raises(InvalidTag):
        keys.unwrap(wrapped, "something-else")


def test_a_concurrent_duplicate_upload_uses_the_winner(
    household: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    winner = services.upload(PDF, "a.pdf", AUDIT).document
    real_filter = Document.objects.filter
    calls = {"n": 0}

    class Empty:
        def first(self) -> None:
            return None

    def filter_(*args: Any, **kwargs: Any) -> Any:
        calls["n"] += 1
        return Empty() if calls["n"] == 1 else real_filter(*args, **kwargs)

    monkeypatch.setattr(Document.objects, "filter", filter_)
    result = services.upload(PDF, "b.pdf", AUDIT)
    assert result.deduplicated is True
    assert result.document.id == winner.id
