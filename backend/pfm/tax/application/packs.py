"""Summary pack for the chartered accountant: Excel and PDF, stored in the vault, audited.

The pack model is built once from a saved snapshot or the live estimate, so the files, the screen
and the snapshot show the same figures (SC-007). PAN is masked unless the owner opts in."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from pfm.audit.application.services import AuditActor
from pfm.common.clock import get_clock, household_today
from pfm.identity.application.membership import Actor
from pfm.tax.application import access, ais, auditing, errors, estimates, profile
from pfm.tax.infrastructure import models as m


def build_model(
    actor: Actor,
    person_id: uuid.UUID,
    fy: int,
    snapshot: m.Snapshot | None,
    as_of: dt.date,
    pan_mode: str,
) -> dict[str, Any]:
    estimate = snapshot.result if snapshot else estimates.live(actor, person_id, fy, as_of).estimate
    prof = profile.latest(person_id)
    pan = profile.full_pan(prof) if pan_mode == "full" else profile.masked_pan(prof)
    unexplained = []
    for imp in m.AisImport.objects.filter(person_id=person_id, financial_year=fy, status="read"):
        for item in imp.items.all():
            if item.match_status != "matched" and not ais._explained(item)[0]:
                unexplained.append(ais.item_json(item))
    return {
        "title": f"Tax summary for FY {fy}-{(fy + 1) % 100:02d} (AY {estimate['assessment_year']})",
        "person_id": str(person_id),
        "pan": pan or "Not recorded",
        "estimate": estimate,
        "ais_unexplained": unexplained,
        "from_snapshot": str(snapshot.id) if snapshot else None,
        "statement": estimate["label"],
    }


def request(
    actor: Actor, audit: AuditActor, person_id: uuid.UUID, fy: int, data: dict[str, Any]
) -> m.Pack:
    access.require_view(actor, person_id)
    snapshot = None
    if data.get("snapshot_id"):
        snapshot = m.Snapshot.objects.filter(
            id=data["snapshot_id"], person_id=person_id, financial_year=fy
        ).first()
        if snapshot is None:
            raise errors.NotFound("That saved estimate does not exist for this person and year.")
    as_of = data.get("as_of")
    if isinstance(as_of, str) and as_of:
        try:
            as_of = dt.date.fromisoformat(as_of)
        except ValueError as exc:
            raise errors.Invalid("as_of must be a date like 2026-11-30.") from exc
    full = bool(data.get("include_full_pan"))
    if full and not actor.is_owner:
        raise errors.Forbidden("Only the household owner can include a full PAN.")
    pack: m.Pack = m.Pack.objects.create(
        person_id=person_id,
        financial_year=fy,
        snapshot=snapshot,
        basis_date=as_of or household_today(),
        pan_mode="full" if full else "masked",
        requested_by=str(audit.actor_id),
    )
    auditing.write(
        audit,
        "tax.export",
        "tax_summary_pack",
        pack.id,
        None,
        {"id": str(pack.id), "financial_year": fy, "pan_mode": pack.pan_mode},
    )
    return pack


def build(actor: Actor, audit: AuditActor, pack: m.Pack) -> m.Pack:
    from pfm.documents.application import services as vault
    from pfm.tax.infrastructure import pdf_pack, xlsx_pack

    pack.status = "building"
    pack.save(update_fields=["status"])
    try:
        model = build_model(
            actor,
            pack.person_id,
            pack.financial_year,
            pack.snapshot,
            pack.basis_date,
            pack.pan_mode,
        )
        stem = f"tax-summary-{pack.financial_year}-{str(pack.id)[:8]}"
        xlsx = vault.store(xlsx_pack.render(model), f"{stem}.xlsx", audit, source="tax_pack")
        pdf = vault.store(pdf_pack.render(model), f"{stem}.pdf", audit, source="tax_pack")
    except Exception as exc:  # the pack is marked failed with a reason; nothing half-built is kept
        pack.status = "failed"
        pack.failure_reason = f"{type(exc).__name__}: {exc}"[:500]
        pack.save(update_fields=["status", "failure_reason"])
        return pack
    pack.xlsx_document_id, pack.pdf_document_id = xlsx.document.id, pdf.document.id
    pack.status, pack.built_at = "ready", get_clock().now()
    pack.save(update_fields=["xlsx_document_id", "pdf_document_id", "status", "built_at"])
    return pack


def pack_json(p: m.Pack) -> dict[str, Any]:
    return {
        "id": str(p.id),
        "financial_year": p.financial_year,
        "status": p.status,
        "pan_mode": p.pan_mode,
        "xlsx_document_id": str(p.xlsx_document_id) if p.xlsx_document_id else None,
        "pdf_document_id": str(p.pdf_document_id) if p.pdf_document_id else None,
        "built_at": p.built_at.isoformat() if p.built_at else None,
        "failure_reason": p.failure_reason,
    }


def get_pack(actor: Actor, pack_id: uuid.UUID) -> m.Pack:
    try:
        pack: m.Pack = m.Pack.objects.get(id=pack_id)
    except m.Pack.DoesNotExist as exc:
        raise errors.NotFound("That pack does not exist.") from exc
    access.require_view(actor, pack.person_id)
    return pack
