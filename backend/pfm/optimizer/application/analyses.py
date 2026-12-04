"""Saved analyses: append-only records of snapshot, request and result (research R12, US7)."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor
from pfm.common.clock import get_clock
from pfm.identity.application.membership import Actor
from pfm.optimizer.application import audit as ae
from pfm.optimizer.application import evaluate as ev
from pfm.optimizer.application import ports as ports_mod
from pfm.optimizer.application import present
from pfm.optimizer.application import snapshot as snapshot_mod
from pfm.optimizer.application.errors import Invalid, NotFound
from pfm.optimizer.domain import diff, engine
from pfm.optimizer.domain.model import (
    ENGINE_VERSION,
    EvaluationRequest,
    InputSnapshot,
    canonical,
    inputs_hash,
    restore,
)
from pfm.optimizer.infrastructure.models import OptimizerAnalysis, OptimizerAnalysisState

RESTORE_WINDOW = dt.timedelta(days=30)
PAGE = 50


def summary(row: OptimizerAnalysis) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "title": row.title,
        "mode": row.mode,
        "as_of": row.as_of.isoformat(),
        "created_at": row.created_at.isoformat(),
        "flags": list(row.flags),
    }


def detail(row: OptimizerAnalysis) -> dict[str, Any]:
    return {
        **summary(row),
        "request": present.to_api(row.request),
        "result": present.to_api(row.result),
        "inputs_hash": row.inputs_hash,
        "engine_version": row.engine_version,
    }


def _state(analysis_id: uuid.UUID) -> OptimizerAnalysisState | None:
    return OptimizerAnalysisState.objects.filter(analysis_id=analysis_id).first()


def mine(qs: Any, actor: Actor) -> Any:
    """A member sees only what they saved: a saved result names loans their view may not show."""
    return qs if actor.is_owner else qs.filter(created_by=str(actor.user_id))


def get_row(
    analysis_id: uuid.UUID, actor: Actor, *, include_deleted: bool = False
) -> OptimizerAnalysis:
    row: OptimizerAnalysis | None = mine(
        OptimizerAnalysis.objects.filter(id=analysis_id), actor
    ).first()
    state = _state(analysis_id) if row else None
    if row is None or (state is not None and state.deleted_at is not None and not include_deleted):
        raise NotFound("No such analysis.")
    return row


@transaction.atomic
def save(actor: Actor, audit_actor: AuditActor, title: str, body: Any) -> dict[str, Any]:
    title = str(title or "").strip()
    if not title or len(title) > 120:
        raise Invalid("Give the analysis a title of up to 120 characters.")
    request, sources = ev.parse_request(body)
    snap, result = ev.run(actor, request, sources)
    row = OptimizerAnalysis.objects.create(
        title=title,
        mode=request.mode,
        as_of=snap.as_of,
        engine_version=ENGINE_VERSION,
        inputs_hash=inputs_hash(snap, request),
        snapshot=canonical(snap),
        request=canonical(request),
        result=canonical(result),
        flags=list(result.flags),
        created_by=audit_actor.actor_id,
    )
    ae.audit(
        audit_actor,
        ae.ANALYSIS_SAVED,
        "optimizer_analysis",
        row.id,
        None,
        {"mode": row.mode, "inputs_hash": row.inputs_hash, "flags": list(row.flags)},
    )
    return detail(row)


def list_page(actor: Actor, cursor: str | None) -> dict[str, Any]:
    deleted = OptimizerAnalysisState.objects.filter(deleted_at__isnull=False).values("analysis_id")
    qs = mine(OptimizerAnalysis.objects.exclude(id__in=deleted), actor).order_by(
        "-created_at", "-id"
    )
    try:
        start = max(0, int(cursor or 0))
    except ValueError as exc:
        raise Invalid("cursor must be a whole number.") from exc
    rows = list(qs[start : start + PAGE + 1])
    more = str(start + PAGE) if len(rows) > PAGE else None
    return {"results": [summary(r) for r in rows[:PAGE]], "next_cursor": more}


@transaction.atomic
def delete(actor: Actor, audit_actor: AuditActor, analysis_id: uuid.UUID) -> None:
    row = get_row(analysis_id, actor)
    now = get_clock().now()
    OptimizerAnalysisState.objects.update_or_create(
        analysis_id=row.id, defaults={"deleted_at": now, "deleted_by": audit_actor.actor_id}
    )
    ae.audit(audit_actor, ae.ANALYSIS_DELETED, "optimizer_analysis", row.id)


@transaction.atomic
def restore_deleted(
    actor: Actor, audit_actor: AuditActor, analysis_id: uuid.UUID
) -> dict[str, Any]:
    row = get_row(analysis_id, actor, include_deleted=True)
    state = _state(analysis_id)
    if state is None or state.deleted_at is None:
        return detail(row)
    if get_clock().now() - state.deleted_at > RESTORE_WINDOW:
        raise NotFound("This analysis was removed more than 30 days ago.")
    state.deleted_at, state.deleted_by = None, None
    state.save()
    ae.audit(audit_actor, ae.ANALYSIS_RESTORED, "optimizer_analysis", row.id)
    return detail(row)


def recompute(actor: Actor, analysis_id: uuid.UUID) -> dict[str, Any]:
    """The saved result beside one on today's data, and what changed in the inputs (FR-015)."""
    row = get_row(analysis_id, actor)
    saved_snapshot: InputSnapshot = restore(InputSnapshot, row.snapshot)
    request: EvaluationRequest = restore(EvaluationRequest, row.request)
    sources = saved_snapshot.liquidity.source_account_ids
    current_snapshot = snapshot_mod.build(
        actor, source_account_ids=sources, legal_view=request.include_legal_view
    )
    current = engine.evaluate(current_snapshot, request, ports_mod.get().simulator)
    changes = diff.changed_inputs(saved_snapshot, current_snapshot)
    return {
        "saved": present.to_api(row.result),
        "current": present.to_api(canonical(current)),
        "engine_changed": row.engine_version != ENGINE_VERSION,
        "changed_inputs": [
            {
                "field": c.field,
                "loan_id": c.loan_id,
                "was": c.was,
                "now": c.now,
                "explanation": c.explanation,
            }
            for c in changes
        ],
    }
