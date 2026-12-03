"""Intake: store the original in the vault, create the import, start the pipeline (FR-001, FR-002).

The vault fingerprints the file first (F09). The same file again is never a second import: the
existing one is returned, so an upload is safe to repeat.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from django.conf import settings
from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.problems import NotVisible
from pfm.common.tenancy import current_tenant_id
from pfm.documents.application import services as documents
from pfm.identity.application.membership import Actor
from pfm.ingestion.infrastructure.models import Import


@dataclass(frozen=True)
class Submitted:
    imp: Import
    created: bool  # False: this exact file was already imported


def create_import(
    data: bytes,
    filename: str,
    audit: AuditActor,
    *,
    source: str = "upload",
    source_ref: dict[str, Any] | None = None,
    issuer_hint: str | None = None,
    kind: str = "statement",
    supersedes: uuid.UUID | None = None,
    account_id: uuid.UUID | None = None,
    details: dict[str, Any] | None = None,
) -> Submitted:
    stored = documents.store(
        data,
        filename,
        audit,
        source="email" if source == "email" else "ingestion",
        details=details,
    )
    with transaction.atomic():
        existing = Import.objects.filter(document_id=stored.document.id).first()
        if existing is not None:
            return Submitted(existing, False)
        superseded = None
        if supersedes is not None:
            superseded = Import.objects.filter(id=supersedes).first()
            if superseded is None:
                raise NotVisible("No such import to replace.")
        imp = Import.objects.create(
            document_id=stored.document.id,
            kind=kind,
            source=source,
            source_ref=source_ref,
            issuer_hint=issuer_hint or _hint_from_name(filename),
            supersedes_import=superseded,
            account_id=account_id,
            created_by=audit.actor_id,
        )
        record_audit(
            audit, "create", "ingestion_import", imp.id, after={"source": source, "kind": kind}
        )
        if superseded is not None:
            record_audit(
                audit, "supersede", "ingestion_import", superseded.id, after={"by": str(imp.id)}
            )
    return Submitted(imp, True)


def _hint_from_name(filename: str) -> str | None:
    stem = filename.rsplit(".", 1)[0].strip()
    return stem[:80] or None


def dispatch(import_id: uuid.UUID, actor: Actor | None = None) -> None:
    """Run the pipeline now (inline mode) or queue it for a worker."""
    if getattr(settings, "CELERY_TASK_ALWAYS_EAGER", False):
        from pfm.ingestion.application import runner

        runner.process(import_id)
        return
    from pfm.ingestion.infrastructure import tasks

    tasks.process_import.delay(str(current_tenant_id()), str(import_id))


def submit(actor: Actor, audit: AuditActor, data: bytes, filename: str, **kwargs: Any) -> Submitted:
    result = create_import(data, filename, audit, **kwargs)
    if result.created:
        dispatch(result.imp.id, actor)
    return Submitted(Import.objects.get(id=result.imp.id), result.created)
