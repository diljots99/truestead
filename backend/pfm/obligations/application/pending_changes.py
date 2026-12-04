"""Assistant (connector) proposals: they take effect only when the owner confirms (FR-004d, R17).

A confirmed change runs the same services as the UI, with the same validation, and is audited
with the connector's identity as well as the owner's.
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor
from pfm.common.clock import get_clock
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import Actor
from pfm.obligations.application import audit_events as ae
from pfm.obligations.application import coverage, obligations, parse, visibility
from pfm.obligations.infrastructure.models import PendingChange

KINDS = ("create_obligation", "update_obligation", "create_coverage")
EXPIRES_AFTER = dt.timedelta(days=7)


def pending_json(p: PendingChange) -> dict[str, Any]:
    return {
        "id": str(p.id),
        "kind": p.kind,
        "payload": p.payload,
        "state": p.state,
        "result_ref": str(p.result_ref) if p.result_ref else None,
    }


def _check(kind: str, payload: dict[str, Any]) -> None:
    """Validate with the same parsers the UI uses, so a bad proposal is refused at once."""
    if kind == "create_obligation":
        parse.obligation_from(payload)
    elif kind == "update_obligation":
        parse.uuid_of(payload.get("obligation_id"), "obligation_id")
        if isinstance(payload.get("new_terms"), dict):
            parse.terms_from(payload["new_terms"])
    elif kind == "create_coverage":  # pragma: no branch
        for name in ("obligation_id", "match_id", "first_occurrence_id"):
            if parse.uuid_of(payload.get(name), name) is None:
                raise Problem(f"{name} is required.", code="validation_error")
        if not isinstance(payload.get("periods_covered"), int):
            raise Problem("periods_covered is required.", code="validation_error")


def propose(
    audit: AuditActor, kind: str, payload: dict[str, Any], proposed_by: str
) -> PendingChange:
    if kind not in KINDS:
        raise Problem("Unknown kind of change.", code="invalid_kind")
    _check(kind, payload)
    row = PendingChange.objects.create(kind=kind, payload=payload, proposed_by=proposed_by)
    ae.audit(
        ae.CONNECTOR_PROPOSED,
        "pending_change",
        row.id,
        None,
        {"kind": kind, "by": proposed_by},
        audit,
    )
    return row  # type: ignore[no-any-return]


def listing() -> list[PendingChange]:
    now = get_clock().now()
    PendingChange.objects.filter(state="pending", created_at__lt=now - EXPIRES_AFTER).update(
        state="expired"
    )
    return list(PendingChange.objects.filter(state="pending").order_by("created_at"))


def _get(change_id: uuid.UUID) -> PendingChange:
    row = PendingChange.objects.filter(id=change_id).first()
    if row is None:
        raise NotVisible("No such change.")
    if row.state != "pending":
        raise Conflict("This change was already answered.")
    return row  # type: ignore[no-any-return]


@transaction.atomic
def confirm(actor: Actor, audit: AuditActor, change_id: uuid.UUID) -> PendingChange:
    row = _get(change_id)
    p = row.payload
    result: uuid.UUID | None
    if row.kind == "create_obligation":
        result = obligations.create(actor, audit, parse.obligation_from(p)).id
    elif row.kind == "update_obligation":
        ob = visibility.get_obligation(actor, uuid.UUID(str(p["obligation_id"])))
        fields = {
            k: v
            for k, v in p.items()
            if k in ("payee_label", "property_label", "watched_sender", "notify_owner_when_overdue")
        }
        if isinstance(p.get("new_terms"), dict):
            fields["new_terms"] = parse.terms_from(p["new_terms"])
        obligations.update(actor, audit, ob, fields)
        result = ob.id
    else:
        ob = visibility.get_obligation(actor, uuid.UUID(str(p["obligation_id"])))
        paid = p.get("offer_paid_periods")
        free = p.get("offer_free_periods")
        cov = coverage.create(
            actor,
            audit,
            ob,
            uuid.UUID(str(p["match_id"])),
            uuid.UUID(str(p["first_occurrence_id"])),
            int(p["periods_covered"]),
            p.get("offer_text"),
            paid,
            free,
        )
        result = cov.id
    row.state, row.confirmed_by, row.result_ref = "confirmed", str(actor.user_id), result
    row.save()
    ae.audit(
        ae.CONNECTOR_CONFIRMED,
        "pending_change",
        row.id,
        None,
        {"kind": row.kind, "by": row.proposed_by},
        audit,
    )
    return row


@transaction.atomic
def reject(actor: Actor, audit: AuditActor, change_id: uuid.UUID) -> PendingChange:
    row = _get(change_id)
    row.state, row.confirmed_by = "rejected", str(actor.user_id)
    row.save()
    ae.audit(ae.CONNECTOR_REJECTED, "pending_change", row.id, None, {"by": row.proposed_by}, audit)
    return row
