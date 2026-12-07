"""AIS and 26AS: import from the vault, match every item against platform facts, explain gaps.

A document is used only when its own totals tie out; otherwise the import is `needs_review` and no
item is kept (Principle III). Raw TAN/PAN of deductors are never stored: only a hash."""

from __future__ import annotations

import hashlib
import uuid
from decimal import Decimal
from typing import Any

from pfm.audit.application.services import AuditActor
from pfm.common.clock import get_clock
from pfm.identity.application.membership import Actor
from pfm.tax.application import access, auditing, errors
from pfm.tax.application.ports import get_ports
from pfm.tax.application.present import money, money_req
from pfm.tax.domain import documents as docs
from pfm.tax.domain import reconcile as rec
from pfm.tax.domain.types import SourceRef
from pfm.tax.infrastructure import models as m

KINDS = {"ais", "form_26as"}


def _explained(item: m.AisItem) -> tuple[bool, str | None]:
    note = item.notes.order_by("-created_at", "-id").first()
    return (bool(note and note.state == "explained"), note.note if note else None)


def item_json(item: m.AisItem) -> dict[str, Any]:
    explained, note = _explained(item)
    return {
        "id": str(item.id),
        "category": item.category,
        "source_name": item.source_name,
        "period_from": item.period_from.isoformat(),
        "period_to": item.period_to.isoformat(),
        "reported_amount": money_req(item.reported_amount),
        "reported_tds": money(item.reported_tds),
        "match_status": item.match_status,
        "platform_amount": money(item.platform_amount),
        "matched_fact_ref": item.matched_fact_ref,
        "suggestion": item.suggestion,
        "explained": explained,
        "note": note,
    }


def counts(imp: m.AisImport, platform_only: int = 0) -> dict[str, int]:
    items = list(imp.items.all())
    mismatched = [i for i in items if i.match_status != "matched"]
    return {
        "matched": sum(1 for i in items if i.match_status == "matched"),
        "differs": sum(1 for i in items if i.match_status == "differs"),
        "missing_in_platform": sum(1 for i in items if i.match_status == "missing_in_platform"),
        "platform_only": platform_only,
        "unexplained": sum(1 for i in mismatched if not _explained(i)[0]),
    }


def import_json(imp: m.AisImport) -> dict[str, Any]:
    return {
        "id": str(imp.id),
        "kind": imp.kind,
        "financial_year": imp.financial_year,
        "document_id": str(imp.document_id),
        "reader": imp.reader,
        "status": imp.status,
        "item_count": imp.items.count(),
        "counts": counts(imp),
    }


def _hash(name: str) -> str:
    return hashlib.sha256(name.lower().encode()).hexdigest()


def import_document(
    actor: Actor,
    audit: AuditActor,
    person_id: uuid.UUID,
    document_id: uuid.UUID,
    kind: str,
    fy: int,
) -> m.AisImport:
    access.require_view(actor, person_id)
    if kind not in KINDS:
        raise errors.Invalid("Choose AIS or Form 26AS.")
    if m.AisImport.objects.filter(document_id=document_id).exists():
        raise errors.Conflict("That document was already imported.")
    ports = get_ports()
    parsed = ports.documents.read_ais(document_id, kind, fy)
    now = get_clock().now()
    if parsed is None:
        imp: m.AisImport = m.AisImport.objects.create(
            person_id=person_id,
            financial_year=fy,
            document_id=document_id,
            kind=kind,
            reader="none",
            status="failed",
            read_at=now,
        )
        auditing.write(
            audit,
            "tax.import",
            "tax_ais_import",
            imp.id,
            None,
            {"id": str(imp.id), "status": "failed"},
        )
        return imp
    problems = docs.tie_out(parsed)
    imp = m.AisImport.objects.create(
        person_id=person_id,
        financial_year=fy,
        document_id=document_id,
        kind=kind,
        reader=parsed.reader,
        status="needs_review" if problems else "read",
        read_at=now,
    )
    if not problems:
        for row in parsed.rows:
            m.AisItem.objects.create(
                ais_import=imp,
                category=row.category,
                source_name=row.source_name,
                source_ref_hash=_hash(row.source_key or row.source_name),
                period_from=row.period_from,
                period_to=row.period_to,
                reported_amount=row.reported_amount,
                reported_tds=row.reported_tds,
                match_status="missing_in_platform",
            )
        recompute(person_id, imp)
    auditing.write(
        audit,
        "tax.import",
        "tax_ais_import",
        imp.id,
        None,
        {"id": str(imp.id), "status": imp.status, "kind": kind, "financial_year": fy},
    )
    return imp


def recompute(person_id: uuid.UUID, imp: m.AisImport) -> rec.Reconciliation:
    """Match every stored item against what the platform holds now."""
    items = list(imp.items.order_by("period_from", "id"))
    rows = tuple(
        docs.AisRow(
            i.category, i.source_name, i.period_from, i.period_to, i.reported_amount, i.reported_tds
        )
        for i in items
    )
    platform = tuple(get_ports().investments.platform_facts(person_id, imp.financial_year))
    result = rec.reconcile(rows, platform)
    for item, r in zip(items, result.items, strict=True):
        item.match_status = r.status
        item.platform_amount = r.platform_amount
        item.matched_fact_ref = r.fact_ref.as_dict() if r.fact_ref else None
        item.suggestion = r.suggestion
        item.save(
            update_fields=["match_status", "platform_amount", "matched_fact_ref", "suggestion"]
        )
    return result


def get_import(actor: Actor, import_id: uuid.UUID) -> m.AisImport:
    try:
        imp: m.AisImport = m.AisImport.objects.get(id=import_id)
    except m.AisImport.DoesNotExist as exc:
        raise errors.NotFound("That import does not exist.") from exc
    access.require_view(actor, imp.person_id)
    return imp


def list_imports(actor: Actor, person_id: uuid.UUID, fy: int | None) -> list[m.AisImport]:
    access.require_view(actor, person_id)
    qs = m.AisImport.objects.filter(person_id=person_id)
    if fy is not None:
        qs = qs.filter(financial_year=fy)
    return list(qs.order_by("-read_at", "-id"))


def reconciliation(actor: Actor, imp: m.AisImport, status: str | None) -> dict[str, Any]:
    result = recompute(imp.person_id, imp)
    items = list(imp.items.order_by("period_from", "id"))
    rows = [item_json(i) for i in items]
    only = [
        {
            "fact_ref": f.ref.as_dict(),
            "label": f.label or f.source_name,
            "amount": money_req(f.amount),
        }
        for f in result.platform_only
    ]
    if status == "platform_only":
        rows = []
    elif status == "unexplained":
        rows = [r for r in rows if r["match_status"] != "matched" and not r["explained"]]
        only = []
    elif status:
        rows = [r for r in rows if r["match_status"] == status]
        only = []
    return {"items": rows, "platform_only": only, "next_cursor": None}


def add_note(
    actor: Actor, audit: AuditActor, item_id: uuid.UUID, data: dict[str, Any]
) -> m.AisItem:
    try:
        item: m.AisItem = m.AisItem.objects.select_related("ais_import").get(id=item_id)
    except m.AisItem.DoesNotExist as exc:
        raise errors.NotFound("That item does not exist.") from exc
    access.require_view(actor, item.ais_import.person_id)
    state = data.get("state")
    if state not in ("explained", "reopened"):
        raise errors.Invalid("Choose explained or reopened.")
    if state == "explained" and not (data.get("note") or "").strip():
        raise errors.Invalid("Say how you explained the difference.")
    linked = data.get("linked_fact_ref")
    if linked:
        linked = SourceRef(
            linked["module"], linked["kind"], str(linked["id"]), linked.get("label", "")
        ).as_dict()
    row: m.AisItemNote = m.AisItemNote.objects.create(
        item=item,
        state=state,
        note=data.get("note"),
        linked_fact_ref=linked or None,
        created_by=str(audit.actor_id),
    )
    auditing.write(
        audit,
        "tax.ais_note",
        "tax_ais_item_note",
        row.id,
        None,
        {"id": str(row.id), "state": state},
    )
    return item


def total_unexplained(imp: m.AisImport) -> Decimal:
    return sum(
        (
            i.reported_amount - (i.platform_amount or Decimal(0))
            for i in imp.items.all()
            if i.match_status != "matched" and not _explained(i)[0]
        ),
        Decimal(0),
    )
