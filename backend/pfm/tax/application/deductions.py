"""Deductions by section with limit, allowed, excess and room; unclassified payments are listed
for confirmation (never hidden, Principle IV)."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from pfm.audit.application.services import AuditActor
from pfm.common.clock import household_today
from pfm.identity.application.membership import Actor
from pfm.tax.application import access, auditing, errors, facts, rulesets
from pfm.tax.application.ports import get_ports
from pfm.tax.application.present import money, money_req
from pfm.tax.domain import deductions as ded
from pfm.tax.domain import engine, slabs
from pfm.tax.domain.types import ZERO, DeductionItem, SourceRef
from pfm.tax.infrastructure import models as m


def _item_json(item: DeductionItem, state: str) -> dict[str, Any]:
    ref = (
        item.source_refs[0]
        if item.source_refs
        else SourceRef("tax", "item", item.label, item.label)
    )
    return {
        "source_ref": ref.as_dict(),
        "label": item.label,
        "amount": money_req(item.amount),
        "state": state,
        "status": item.status,
    }


def sections(
    actor: Actor, person_id: uuid.UUID, fy: int, as_of: dt.date | None = None
) -> dict[str, Any]:
    access.require_view(actor, person_id)
    resolved = rulesets.resolve(fy)
    assembly = facts.assemble(person_id, fy, resolved.rules, as_of or household_today())
    # Show the sections under the old regime (the one that has them all) with regime markers.
    results = engine.deduction_results(assembly.facts, resolved.rules, "old")
    age_band = slabs.band_for(resolved.rules.regimes["old"], assembly.facts.age)
    del age_band
    rows = []
    for r in results:
        rows.append(
            {
                "section": r.section,
                "name": r.name,
                "regimes": list(r.regimes),
                "limit": money(r.limit),
                "claimed": money_req(r.claimed),
                "allowed": money_req(r.allowed),
                "excess": money_req(r.excess),
                "room": money(r.room),
                "items": [_item_json(i, s) for i, s in r.items],
            }
        )
    possible = ded.possibly_eligible(assembly.facts.deductions, resolved.rules)
    if possible:
        rows.append(
            {
                "section": "possibly_eligible",
                "name": "Possibly eligible: please confirm",
                "regimes": [],
                "limit": None,
                "claimed": money_req(sum((i.amount for i in possible), ZERO)),
                "allowed": money_req(ZERO),
                "excess": money_req(ZERO),
                "room": None,
                "items": [_item_json(i, "possibly_eligible") for i in possible],
            }
        )
    return {"rule_set": rulesets.ref_json(resolved), "items": rows}


def classify(
    actor: Actor, audit: AuditActor, person_id: uuid.UUID, fy: int, data: dict[str, Any]
) -> dict[str, Any]:
    access.require_view(actor, person_id)
    decision = data.get("decision")
    raw = data.get("source_ref") or {}
    if decision not in ("confirmed", "rejected") or not raw.get("id"):
        raise errors.Invalid("Say which payment, and whether you confirm or reject it.")
    resolved = rulesets.resolve(fy)
    section = data.get("section")
    if decision == "confirmed" and section not in resolved.rules.sections:
        raise errors.Invalid("Choose a section that exists in this year's rules.")
    ref = SourceRef(
        raw.get("module", "tax"), raw.get("kind", "item"), str(raw["id"]), raw.get("label", "")
    )
    key = facts.source_key(ref) if ref.module != "tax" else f"label:{ref.id}"
    row = m.DeductionClassification.objects.create(
        person_id=person_id,
        financial_year=fy,
        source_ref=ref.as_dict(),
        source_key=key,
        decision=decision,
        section=section if decision == "confirmed" else None,
        note=data.get("note"),
        created_by=str(audit.actor_id),
    )
    auditing.write(
        audit,
        "tax.classification",
        "tax_deduction_classification",
        row.id,
        None,
        {"id": str(row.id), "decision": decision, "section": section, "financial_year": fy},
    )
    return sections(actor, person_id, fy)


def ports_available() -> bool:
    return get_ports() is not None
