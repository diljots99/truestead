"""T010: the document table's immutability trigger, partial unique index, content check and RLS."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from django.db import DatabaseError, IntegrityError, connection, transaction

from pfm.common import tenancy
from pfm.documents.infrastructure.models import Document

pytestmark = pytest.mark.django_db


def make(sha: str = "a" * 64, **kw: Any) -> Document:
    values: dict[str, Any] = {
        "sha256": sha,
        "media_type": "application/pdf",
        "size_bytes": 10,
        "storage_key": "k/" + sha[:8],
        "wrapped_data_key": b"w",
        "created_by": "1",
    }
    values.update(kw)
    return Document.objects.create(**values)


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("sha256", "b" * 64),
        ("media_type", "image/png"),
        ("size_bytes", 99),
        ("storage_key", "other"),
        ("wrapped_data_key", b"x"),
        ("created_by", "2"),
        ("created_at", "2000-01-01T00:00:00Z"),
    ],
)
def test_update_of_immutable_columns_is_rejected(household: Any, column: str, value: Any) -> None:
    doc = make()
    with pytest.raises(DatabaseError, match="immutable"), transaction.atomic():
        Document.objects.filter(id=doc.id).update(**{column: value})


def test_mutable_columns_can_change(household: Any) -> None:
    doc = make()
    Document.objects.filter(id=doc.id).update(lifecycle="in_bin", fixity_ok=True)
    doc.refresh_from_db()
    assert doc.lifecycle == "in_bin"


def test_the_single_purge_transition_is_allowed_and_terminal(household: Any) -> None:
    doc = make()
    Document.objects.filter(id=doc.id).update(
        lifecycle="purged", storage_key=None, wrapped_data_key=None
    )
    with pytest.raises(DatabaseError, match="immutable"), transaction.atomic():
        Document.objects.filter(id=doc.id).update(lifecycle="active")


def test_a_purge_may_not_change_the_fingerprint(household: Any) -> None:
    doc = make()
    with pytest.raises(DatabaseError, match="immutable"), transaction.atomic():
        Document.objects.filter(id=doc.id).update(
            lifecycle="purged", storage_key=None, wrapped_data_key=None, sha256="c" * 64
        )


def test_a_purge_must_clear_the_keys(household: Any) -> None:
    doc = make()
    with pytest.raises(DatabaseError, match="immutable"), transaction.atomic():
        Document.objects.filter(id=doc.id).update(lifecycle="purged")


def test_delete_is_rejected_even_for_quarantined_rows(household: Any) -> None:
    doc = make(lifecycle="quarantined", storage_key=None, wrapped_data_key=None)
    with pytest.raises(DatabaseError), transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM document WHERE id = %s", [doc.id])


def test_binned_and_active_may_share_a_fingerprint_but_two_active_may_not(household: Any) -> None:
    make(lifecycle="in_bin")
    make()
    with pytest.raises(IntegrityError), transaction.atomic():
        make()


def test_content_is_required_unless_purged_or_quarantined(household: Any) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        make(sha="d" * 64, storage_key=None)
    make(sha="e" * 64, lifecycle="quarantined", storage_key=None, wrapped_data_key=None)
    make(sha="f" * 64, lifecycle="purged", storage_key=None, wrapped_data_key=None)


def test_row_level_security_hides_other_households(household: Any, other_household: Any) -> None:
    make()
    with tenancy.tenant_context(other_household["tenant"].id):
        assert Document.objects.count() == 0
        with connection.cursor() as cursor:
            cursor.execute("SELECT count(*) FROM document")
            assert cursor.fetchone()[0] == 0
            for table in ("document_detail", "document_filename", "document_link"):
                cursor.execute(f"SELECT count(*) FROM {table}")
                assert cursor.fetchone()[0] == 0
    with pytest.raises(DatabaseError), transaction.atomic(), connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO document_link (id, tenant_id, document_id, target_type, target_id, "
            "is_evidence, state, created_at, created_by) VALUES (%s, %s, %s, 'x', %s, false, "
            "'active', now(), '1')",
            [uuid.uuid4(), other_household["tenant"].id, uuid.uuid4(), uuid.uuid4()],
        )


def test_document_types_are_read_only_to_the_app_role(household: Any) -> None:
    with connection.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM document_type")
        assert cursor.fetchone()[0] >= 20
    with pytest.raises(DatabaseError), transaction.atomic(), connection.cursor() as cursor:
        cursor.execute("DELETE FROM document_type")
