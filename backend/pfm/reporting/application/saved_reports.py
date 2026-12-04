"""Save, rename, remove and regenerate reports (US7, research R7)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.clock import get_clock
from pfm.common.problems import NotVisible, Problem
from pfm.identity.application.membership import Actor
from pfm.reporting.application import reports
from pfm.reporting.application.generate import Generated
from pfm.reporting.domain import checks, differences
from pfm.reporting.domain.model import ReportParams
from pfm.reporting.infrastructure import repository
from pfm.reporting.infrastructure.models import GeneratedReport


class NameTaken(Problem):
    code = "name_required"
    title = "Give the report a name"


def _visible(actor: Actor, report: GeneratedReport | None) -> GeneratedReport:
    """Owners see every saved report; members only those made for their own figures."""
    if report is None:
        raise NotVisible("No such report.")
    if not actor.is_owner:
        params = ReportParams.from_json(report.params)
        if params.scope.person_id != actor.person_id:
            raise NotVisible("No such report.")
    return report


def get(actor: Actor, report_id: uuid.UUID) -> GeneratedReport:
    return _visible(actor, repository.get(report_id))


def list_saved(actor: Actor) -> list[GeneratedReport]:
    return [r for r in repository.saved_reports() if _is_visible(actor, r)]


def _is_visible(actor: Actor, report: GeneratedReport) -> bool:
    try:
        _visible(actor, report)
    except NotVisible:
        return False
    return True


def freeze(actor: Actor, generated: Generated) -> GeneratedReport:
    """An unsaved frozen copy, needed so an export has a fixed result to render."""
    return repository.store(generated, str(actor.user_id), saved=False, name=None)


@transaction.atomic
def save(actor: Actor, params: ReportParams, name: str, audit: AuditActor) -> GeneratedReport:
    if not name.strip():
        raise NameTaken("Give the report a name so you can find it later.")
    generated = reports.run(actor, params)
    row = repository.store(generated, str(actor.user_id), saved=True, name=name.strip())
    record_audit(
        audit, "save", "generated_report", row.id, after={"name": row.name, "hash": row.result_hash}
    )
    return row


@transaction.atomic
def mark_saved(actor: Actor, report_id: uuid.UUID, name: str, audit: AuditActor) -> GeneratedReport:
    """Keep an export's frozen copy as a named saved report."""
    if not name.strip():
        raise NameTaken("Give the report a name so you can find it later.")
    row = get(actor, report_id)
    row.saved, row.name = True, name.strip()
    row.save(update_fields=["saved", "name"])
    record_audit(audit, "save", "generated_report", row.id, after={"name": row.name})
    return row


@transaction.atomic
def rename(actor: Actor, report_id: uuid.UUID, name: str, audit: AuditActor) -> GeneratedReport:
    if not name.strip():
        raise NameTaken("Give the report a name.")
    row = get(actor, report_id)
    before = row.name
    row.name = name.strip()
    row.save(update_fields=["name"])
    record_audit(
        audit,
        "rename",
        "generated_report",
        row.id,
        before={"name": before},
        after={"name": row.name},
    )
    return row


@transaction.atomic
def remove(actor: Actor, report_id: uuid.UUID, audit: AuditActor) -> None:
    """Soft removal; exports that use the report keep their own copy."""
    row = get(actor, report_id)
    row.removed_at = get_clock().now()
    row.saved = False
    row.save(update_fields=["removed_at", "saved"])
    record_audit(audit, "remove", "generated_report", row.id, before={"name": row.name})


@dataclass
class Regenerated:
    outcome: str  # identical | differences | integrity_alert
    saved: GeneratedReport
    fresh: Generated
    differences: differences.Differences | None
    final: bool


def regenerate(actor: Actor, report_id: uuid.UUID, audit: AuditActor) -> Regenerated:
    """Recompute a saved report. Identical for a locked period, or a difference list for the rest."""
    saved = get(actor, report_id)
    params = ReportParams.from_json(saved.params)
    fresh = reports.run(actor, params)
    final_then = saved.data_state == "final"
    check = checks.run("locked_regeneration", saved.result_hash, fresh.stamp.result_hash)
    if saved.result_hash == fresh.stamp.result_hash:
        outcome, diff = "identical", None
    elif final_then and fresh.stamp.data_state == "final":
        outcome, diff = "integrity_alert", None  # locked data should not move
    else:
        outcome = "differences"
        diff = differences.diff(
            saved.result,
            fresh.result,
            repository.unpack_index(saved.source_index),
            fresh.source_index,
        )
    record_audit(
        audit,
        "regenerate",
        "generated_report",
        saved.id,
        after={"outcome": outcome, "locked_check_ok": check.ok},
    )
    return Regenerated(outcome, saved, fresh, diff, final_then)


@transaction.atomic
def resave(actor: Actor, report_id: uuid.UUID, audit: AuditActor) -> GeneratedReport:
    """Replace a saved report by a regenerated one; the old row points to its successor."""
    old = get(actor, report_id)
    params = ReportParams.from_json(old.params)
    generated = reports.run(actor, params)
    row = repository.store(generated, str(actor.user_id), saved=True, name=old.name)
    old.superseded_by = row.id
    old.save(update_fields=["superseded_by"])
    record_audit(audit, "resave", "generated_report", row.id, after={"supersedes": str(old.id)})
    return row


def summary(row: GeneratedReport) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "name": row.name,
        "params": row.params,
        "generated_at": row.generated_at.isoformat(),
        "data_state": row.data_state,
        "to_date": row.to_date,
        "incomplete": row.incomplete,
        "result_hash": row.result_hash,
        "saved": row.saved,
        "superseded_by": str(row.superseded_by) if row.superseded_by else None,
    }
