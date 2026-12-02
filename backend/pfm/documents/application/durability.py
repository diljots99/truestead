"""Ongoing integrity: fixity re-hashing and the orphan sweep (research R10).

Fixity re-reads each stored original, decrypts it and compares its SHA-256 with the fingerprint
recorded at upload. A mismatch or a missing object is a visible failure, never silent.
"""

from __future__ import annotations

import hashlib
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from django.db.models import F

from pfm.audit.application.services import SYSTEM
from pfm.common.clock import get_clock
from pfm.common.tenancy import current_tenant_id, tenant_context
from pfm.documents.application import audit as vault_audit
from pfm.documents.application import services
from pfm.documents.infrastructure.models import Document
from pfm.documents.infrastructure.storage import get_store
from pfm.identity.application.membership import all_tenant_ids

ORPHAN_GRACE_SECONDS = 24 * 60 * 60


@dataclass
class FixityReport:
    checked: int = 0
    failed: list[str] = field(default_factory=list)


def _intact(document: Document) -> bool:
    try:
        return hashlib.sha256(services.read(document)).hexdigest() == document.sha256
    except Exception:
        return False


def fixity_check(batch: int = 100) -> FixityReport:
    """Re-hash up to `batch` documents, the longest-unchecked first (never-checked come first)."""
    report = FixityReport()
    due = Document.objects.filter(lifecycle__in=["active", "in_bin"]).order_by(
        F("fixity_checked_at").asc(nulls_first=True), "id"
    )[:batch]
    for document in list(due):
        ok = _intact(document)
        Document.objects.filter(id=document.id).update(
            fixity_checked_at=get_clock().now(), fixity_ok=ok
        )
        report.checked += 1
        if not ok:
            report.failed.append(str(document.id))
            vault_audit.audit_document(
                SYSTEM, "fixity_failure", document, after={"sha256": document.sha256}
            )
    return report


@dataclass
class SweepReport:
    deleted: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)


def orphan_sweep(now: float | None = None) -> SweepReport:
    """Delete objects no document references (older than 24 hours); report rows with no object."""
    store = get_store()
    tenant = str(current_tenant_id())
    now = time.time() if now is None else now
    referenced = set(
        Document.objects.exclude(storage_key__isnull=True).values_list("storage_key", flat=True)
    )
    report = SweepReport()
    for key, stored_at in store.list_objects():
        is_orphan = key.startswith(f"{tenant}/") and key not in referenced
        if is_orphan and now - stored_at > ORPHAN_GRACE_SECONDS:
            store.delete(key)
            report.deleted.append(key)
    for document in Document.objects.exclude(storage_key__isnull=True).only("id", "storage_key"):
        assert document.storage_key is not None
        if not store.exists(document.storage_key):
            report.missing.append(str(document.id))
    return report


def for_every_household[T](job: Callable[[], T]) -> dict[str, T]:
    """Run a per-household job for each household (system context)."""
    results: dict[str, T] = {}
    for tenant_id in all_tenant_ids():
        with tenant_context(tenant_id):
            results[str(tenant_id)] = job()
    return results
