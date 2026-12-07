"""Stored flags: upsert with owner state preserved, never deleted (research R9, T049, T062)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from django.db import transaction

from pfm.audit.application.services import SYSTEM, AuditActor, record_audit
from pfm.common.clock import get_clock
from pfm.credit.application import access, errors
from pfm.credit.domain.flags import FlagSpec
from pfm.credit.infrastructure.models import BureauReport, CrossCheckFlag
from pfm.identity.application.membership import Actor

CLEARED = "cleared"
LIVE = ("open", "acknowledged", "disputed")


@dataclass
class UpsertResult:
    created: int = 0
    cleared: int = 0
    unchanged: int = 0


def upsert(
    report: BureauReport,
    specs: list[FlagSpec],
    account_ids: dict[str, uuid.UUID],
    enquiry_ids: dict[str, uuid.UUID],
    initial_disputed: set[str],
    audit: AuditActor = SYSTEM,
) -> UpsertResult:
    """Bring the report's flags in line with `specs`; owner state survives while it holds."""
    out = UpsertResult()
    now = get_clock().now()
    existing = {(f.kind, f.subject_key): f for f in CrossCheckFlag.objects.filter(report=report)}
    wanted: set[tuple[str, str]] = set()
    for spec in specs:
        ident = (spec.kind, spec.subject_key)
        wanted.add(ident)
        fields: dict[str, Any] = {
            "member_id": report.member_id,
            "report_account_id": account_ids.get(spec.account_key) if spec.account_key else None,
            "enquiry_id": enquiry_ids.get(spec.enquiry_key) if spec.enquiry_key else None,
            "platform_record_ref": spec.record,
            "details": spec.details,
            "severity": spec.severity,
        }
        row = existing.get(ident)
        if row is None:
            state = (
                "disputed"
                if spec.kind == "unknown_account" and spec.account_key in initial_disputed
                else "open"
            )
            row = CrossCheckFlag.objects.create(
                report=report,
                kind=spec.kind,
                subject_key=spec.subject_key,
                first_seen_report_id=report.id,
                state=state,
                state_changed_at=now,
                **fields,
            )
            if spec.kind == "unknown_account":
                record_audit(
                    audit, "credit.flag.created", "credit_flag", row.id, after={"kind": spec.kind}
                )
            out.created += 1
            continue
        changed = any(getattr(row, k) != v for k, v in fields.items())
        for k, v in fields.items():
            setattr(row, k, v)
        if row.state == CLEARED:  # the condition is back: it is open again
            row.state, row.cleared_reason, row.state_changed_at = "open", None, now
            changed = True
        if changed:
            row.save()
        else:
            out.unchanged += 1
    for ident, row in existing.items():
        if ident not in wanted and row.state != CLEARED:
            row.state, row.cleared_reason, row.state_changed_at = (
                CLEARED,
                "The condition no longer holds.",
                now,
            )
            row.save()
            out.cleared += 1
    return out


def visible(actor: Actor) -> Any:
    return CrossCheckFlag.objects.filter(member_id__in=access.visible_member_ids(actor))


def get(actor: Actor, flag_id: uuid.UUID) -> CrossCheckFlag:
    row: CrossCheckFlag | None = CrossCheckFlag.objects.filter(id=flag_id).first()
    if row is None or not access.can_view_member(actor, row.member_id):
        raise errors.NotFound("No such flag.")
    return row


@transaction.atomic
def set_state(
    actor: Actor, audit: AuditActor, flag_id: uuid.UUID, state: str, reason: str | None
) -> CrossCheckFlag:
    row = get(actor, flag_id)
    if state not in ("open", "acknowledged", "dismissed"):
        raise errors.Invalid("A flag can be acknowledged, dismissed or re-opened.")
    if row.state == CLEARED:
        raise errors.Conflict("This flag is cleared: the condition no longer holds.")
    before = row.state
    row.state, row.state_changed_at, row.state_changed_by = (
        state,
        get_clock().now(),
        str(actor.user_id),
    )
    row.save()
    record_audit(
        audit,
        "credit.flag.state_changed",
        "credit_flag",
        row.id,
        before={"state": before},
        after={"state": state, "reason": reason},
    )
    return row


def list_for(
    actor: Actor,
    *,
    member_id: uuid.UUID | None = None,
    report_id: uuid.UUID | None = None,
    kind: str | None = None,
    state: str | None = None,
) -> list[CrossCheckFlag]:
    qs = visible(actor)
    if member_id:
        qs = qs.filter(member_id=member_id)
    if report_id:
        qs = qs.filter(report_id=report_id)
    if kind:
        qs = qs.filter(kind=kind)
    if state:
        qs = qs.filter(state=state)
    order = {"attention": 0, "review": 1, "info": 2}
    return sorted(qs, key=lambda f: (order[f.severity], -f.created_at.timestamp(), str(f.id)))
