"""T034: fixity re-hashing and the orphan sweep."""

from __future__ import annotations

import time
from typing import Any

import pytest

from pfm.audit.application.services import AuditActor
from pfm.audit.infrastructure.models import AuditRecord
from pfm.documents.application import durability, services
from pfm.documents.infrastructure.models import Document
from pfm.documents.infrastructure.tasks import fixity_check, orphan_sweep

pytestmark = pytest.mark.django_db
AUDIT = AuditActor("user", "1", "api", "")


def pdf(n: int) -> bytes:
    return b"%PDF-1.7\n" + str(n).encode() * 40


def test_fixity_checks_the_oldest_checked_first_and_records_ok(household: Any) -> None:
    docs = [services.upload(pdf(i), f"{i}.pdf", AUDIT).document for i in range(3)]
    first = durability.fixity_check(batch=2)
    assert first.checked == 2 and first.failed == []
    checked = set(Document.objects.filter(fixity_ok=True).values_list("id", flat=True))
    assert len(checked) == 2
    second = durability.fixity_check(batch=2)  # the never-checked one comes first
    assert second.checked == 2
    assert Document.objects.filter(fixity_ok=True).count() == 3
    assert Document.objects.get(id=docs[0].id).fixity_checked_at is not None


def test_a_corrupted_object_is_a_failure_with_an_audit_record(
    household: Any, _memory_object_store: Any
) -> None:
    doc = services.upload(pdf(1), "a.pdf", AUDIT).document
    key = doc.storage_key
    _memory_object_store.objects[key] = _memory_object_store.objects[key][:-1] + b"X"
    report = durability.fixity_check()
    assert report.failed == [str(doc.id)]
    assert Document.objects.get(id=doc.id).fixity_ok is False
    assert AuditRecord.objects.filter(action="fixity_failure", object_id=str(doc.id)).exists()


def test_a_missing_object_is_a_failure(household: Any, _memory_object_store: Any) -> None:
    doc = services.upload(pdf(2), "a.pdf", AUDIT).document
    _memory_object_store.delete(doc.storage_key)
    assert durability.fixity_check().failed == [str(doc.id)]


def test_the_orphan_sweep_deletes_old_unreferenced_objects_and_reports_missing(
    household: Any, _memory_object_store: Any
) -> None:
    keep = services.upload(pdf(3), "a.pdf", AUDIT).document
    lost = services.upload(pdf(4), "b.pdf", AUDIT).document
    tenant = keep.tenant_id
    _memory_object_store.put(f"{tenant}/orphan-old", b"x")
    _memory_object_store.put(f"{tenant}/orphan-new", b"x")
    _memory_object_store.put("other-tenant/orphan", b"x")
    _memory_object_store.stored_at[f"{tenant}/orphan-old"] = time.time() - 48 * 3600
    _memory_object_store.stored_at["other-tenant/orphan"] = time.time() - 48 * 3600
    _memory_object_store.delete(lost.storage_key)
    report = durability.orphan_sweep()
    assert report.deleted == [f"{tenant}/orphan-old"]
    assert report.missing == [str(lost.id)]
    assert _memory_object_store.exists(keep.storage_key)
    assert _memory_object_store.exists(f"{tenant}/orphan-new")  # inside the 24-hour grace
    assert _memory_object_store.exists("other-tenant/orphan")  # not this household's


def test_the_tasks_run_for_every_household(household: Any, other_household: Any) -> None:
    services.upload(pdf(5), "a.pdf", AUDIT)
    assert fixity_check() == 1
    assert orphan_sweep() == 0
