"""Live estimates (computed on read), saved snapshots and their exact reproduction."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from pfm.audit.application.services import AuditActor
from pfm.common.clock import household_today
from pfm.identity.application.membership import Actor
from pfm.tax.application import access, auditing, codec, errors, facts, payments, profile, rulesets
from pfm.tax.application.ports import Ports, get_ports
from pfm.tax.application.present import (
    ESTIMATE_LABEL,
    assessment_label,
    comparison_json,
    computation_json,
    money,
)
from pfm.tax.domain import compare, engine
from pfm.tax.domain.types import ENGINE_VERSION, Computation, Facts
from pfm.tax.infrastructure import models as m


@dataclass
class Live:
    estimate: dict[str, Any]
    old: Computation
    new: Computation
    inputs: Facts
    assembly: facts.Assembly
    resolved: rulesets.Resolved


def check_supported(person_id: uuid.UUID) -> None:
    prof = profile.latest(person_id)
    if prof is not None and prof.residential_status != "resident":
        raise errors.ResidentialStatusNotSupported(
            "Only resident individuals are estimated here. Please ask your chartered accountant.",
        )


def section_names(r: rulesets.Resolved) -> dict[str, str]:
    names = {k: v.name for k, v in r.rules.sections.items()}
    names.update({k: v.name for k, v in r.rules.exemptions.items()})
    names["standard_deduction"] = "Standard deduction"
    return names


def estimate_body(
    person_id: uuid.UUID,
    fy: int,
    as_of: dt.date,
    resolved: rulesets.Resolved,
    assembly: facts.Assembly,
    paid_lines: list[payments.PaidLine],
) -> tuple[dict[str, Any], Computation, Computation]:
    old = engine.compute(assembly.facts, resolved.rules, "old")
    new = engine.compute(assembly.facts, resolved.rules, "new")
    names = section_names(resolved)
    cmp = compare.compare(old, new)
    lower = old if cmp.lower_regime == "old" else new
    paid = payments.total(paid_lines)
    left = lower.total_tax - paid
    body: dict[str, Any] = {
        "person_id": str(person_id),
        "financial_year": fy,
        "assessment_year": assessment_label(fy),
        "label": ESTIMATE_LABEL,
        "rule_set": rulesets.ref_json(resolved),
        "basis_date": as_of.isoformat(),
        "provisional_reasons": assembly.provisional,
        "needs_confirmation": assembly.needs_confirmation,
        "flags_for_ca": assembly.flags_for_ca
        + [{"kind": "other", "message": f, "source_refs": []} for f in old.flags + new.flags],
        "old": computation_json(old, names),
        "new": computation_json(new, names),
        "comparison": comparison_json(old, new),
        "paid_so_far": money(paid),
        "remaining_or_refund": money(abs(left)),
        "expected_refund": left < 0,
        "carry_forward": {h: f"{a:f}" for h, a in lower.carry_forward.items()},
        "foreign_listing": assembly.foreign_listing,
    }
    return body, old, new


def live(
    actor: Actor,
    person_id: uuid.UUID,
    fy: int,
    as_of: dt.date | None = None,
    ports: Ports | None = None,
) -> Live:
    access.require_view(actor, person_id)
    check_supported(person_id)
    as_of = as_of or household_today()
    resolved = rulesets.resolve(fy)
    assembly = facts.assemble(person_id, fy, resolved.rules, as_of, ports)
    lines = payments.paid_lines(person_id, fy, assembly.tds, ports)
    body, old, new = estimate_body(person_id, fy, as_of, resolved, assembly, lines)
    return Live(body, old, new, assembly.facts, assembly, resolved)


def drill_down(
    actor: Actor, person_id: uuid.UUID, fy: int, line_id: str, as_of: dt.date | None = None
) -> list[dict[str, str]]:
    result = live(actor, person_id, fy, as_of)
    refs = engine.refs_of(result.old) | engine.refs_of(result.new)
    if line_id not in refs:
        raise errors.NotFound("That line is not part of this estimate.")
    return [r.as_dict() for r in refs[line_id]]


# --- snapshots --------------------------------------------------------------------------------


def result_hash(result: dict[str, Any]) -> str:
    text = json.dumps(result, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(text.encode()).hexdigest()


def save_snapshot(
    actor: Actor,
    audit: AuditActor,
    person_id: uuid.UUID,
    fy: int,
    label: str | None,
    as_of: dt.date | None = None,
    supersedes: m.Snapshot | None = None,
    resolved: rulesets.Resolved | None = None,
) -> m.Snapshot:
    """Freeze inputs, rule-set version and result. Manual only; never automatic (OQ-7)."""
    result = live(actor, person_id, fy, as_of)
    if resolved is not None:  # a refresh onto a named newer version
        lines = payments.paid_lines(person_id, fy, result.assembly.tds)
        body, _, _ = estimate_body(
            person_id, fy, as_of or household_today(), resolved, result.assembly, lines
        )
        result.estimate, result.resolved = body, resolved
    row: m.Snapshot = m.Snapshot.objects.create(
        person_id=person_id,
        financial_year=fy,
        label=label,
        rule_set_version=result.resolved.version,
        rule_set_hash=result.resolved.version.content_hash,
        rule_set_approval_state=result.resolved.approval_state,
        engine_version=ENGINE_VERSION,
        inputs=codec.dump(result.inputs),
        result=result.estimate,
        basis_date=dt.date.fromisoformat(result.estimate["basis_date"]),
        supersedes=supersedes,
        result_hash=result_hash(result.estimate),
        created_by=str(audit.actor_id),
    )
    auditing.write(
        audit,
        "tax.snapshot",
        "tax_estimate_snapshot",
        row.id,
        None,
        {"id": str(row.id), "financial_year": fy, "person_id": str(person_id)},
    )
    return row


def reproduces(snap: m.Snapshot) -> bool:
    """Recompute from the frozen inputs and the stored rule-set version; the computed parts must be
    identical, and the stored result must still match its hash (SC-003)."""
    if result_hash(snap.result) != snap.result_hash:
        return False
    resolved = rulesets.resolve_version(snap.rule_set_version)
    frozen = codec.load(snap.inputs)
    old = engine.compute(frozen, resolved.rules, "old")
    new = engine.compute(frozen, resolved.rules, "new")
    names = section_names(resolved)
    return bool(
        computation_json(old, names) == snap.result["old"]
        and computation_json(new, names) == snap.result["new"]
        and comparison_json(old, new) == snap.result["comparison"]
    )


def snapshot_json(snap: m.Snapshot) -> dict[str, Any]:
    return {
        "id": str(snap.id),
        "person_id": str(snap.person_id),
        "financial_year": snap.financial_year,
        "label": snap.label,
        "created_at": snap.created_at.isoformat(),
        "supersedes_id": str(snap.supersedes_id) if snap.supersedes_id else None,
        "engine_version": snap.engine_version,
        "reproduces": reproduces(snap),
        "estimate": snap.result,
    }


def get_snapshot(actor: Actor, snapshot_id: uuid.UUID) -> m.Snapshot:
    try:
        snap: m.Snapshot = m.Snapshot.objects.get(id=snapshot_id)
    except m.Snapshot.DoesNotExist as exc:
        raise errors.NotFound("That saved estimate does not exist.") from exc
    access.require_view(actor, snap.person_id)
    return snap


def list_snapshots(actor: Actor, person_id: uuid.UUID, fy: int | None) -> list[m.Snapshot]:
    access.require_view(actor, person_id)
    qs = m.Snapshot.objects.filter(person_id=person_id)
    if fy is not None:
        qs = qs.filter(financial_year=fy)
    return list(qs.order_by("-created_at", "-id"))


def refresh_preview(actor: Actor, snap: m.Snapshot) -> dict[str, Any]:
    newer = rulesets.newer_approved(snap.rule_set_version)
    if newer is None:
        return {
            "available": False,
            "newer_rule_set": None,
            "change_summary": None,
            "effect_on_total": None,
        }
    result = live(actor, snap.person_id, snap.financial_year, snap.basis_date)
    assembly = result.assembly
    body, _, _ = estimate_body(
        snap.person_id, snap.financial_year, snap.basis_date, newer, assembly, []
    )
    lower_old = snap.result["comparison"]["lower_regime"]
    before = snap.result[lower_old]["total_tax"]["amount"]
    after = body[body["comparison"]["lower_regime"]]["total_tax"]["amount"]
    return {
        "available": True,
        "newer_rule_set": rulesets.ref_json(newer),
        "change_summary": newer.version.change_summary,
        "effect_on_total": money(Decimal(after) - Decimal(before)),
    }


def refresh(actor: Actor, audit: AuditActor, snap: m.Snapshot) -> m.Snapshot:
    newer = rulesets.newer_approved(snap.rule_set_version)
    if newer is None:
        raise errors.Conflict("There is no newer approved rule set for this estimate.")
    return save_snapshot(
        actor,
        audit,
        snap.person_id,
        snap.financial_year,
        snap.label,
        snap.basis_date,
        supersedes=snap,
        resolved=newer,
    )


def get_default_ports() -> Ports:
    return get_ports()
