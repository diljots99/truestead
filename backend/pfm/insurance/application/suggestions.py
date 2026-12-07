"""Reading policy documents (FR-001a, research R13): suggestions saved only on confirmation.

Policy schedules, premium and renewal notices and yearly statements go through the F03 reader
port. What it finds is stored encrypted as a suggestion; nothing changes a policy until the owner
confirms, and confirmation uses the same services as manual entry.
"""

from __future__ import annotations

import datetime as dt
import json
import uuid
from decimal import Decimal
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common import fieldcrypt
from pfm.identity.application.membership import Actor
from pfm.insurance.application import access, errors, policies, values
from pfm.insurance.application.ports import get_ports
from pfm.insurance.infrastructure.models import PolicySuggestion

PURPOSE = "insurance-suggestion"
KINDS = ("policy_schedule", "premium_notice", "renewal_notice", "yearly_statement")


def _encode(fields: dict[str, Any]) -> bytes:
    return fieldcrypt.seal(PURPOSE, json.dumps(fields, default=str))


def _decode(row: PolicySuggestion) -> dict[str, Any]:
    return json.loads(fieldcrypt.unseal(PURPOSE, bytes(row.payload_ciphertext)))  # type: ignore[no-any-return]


def suggestion_json(row: PolicySuggestion) -> dict[str, Any]:
    fields = _decode(row)
    shown = {
        k: ("****" + str(v)[-4:] if k == "policy_number" and v else v) for k, v in fields.items()
    }
    return {
        "id": str(row.id),
        "document_id": str(row.document_id),
        "document_kind": row.document_kind,
        "reader": row.reader,
        "status": row.status,
        "matched_policy_id": None if row.matched_policy_id is None else str(row.matched_policy_id),
        "fields": shown,
        "label": "Suggested from your document. Check it before you save.",
    }


@transaction.atomic
def create(
    actor: Actor, audit: AuditActor, document_id: uuid.UUID, kind: str, policy_id: uuid.UUID | None
) -> PolicySuggestion | None:
    """Run the reader. None means no reader could read it: the owner enters the policy by hand."""
    access.require_owner(actor)
    if kind not in KINDS:
        raise errors.Invalid(
            "Choose a policy schedule, premium notice, renewal notice or yearly statement."
        )
    if policy_id is not None:
        access.require(actor, policy_id, "details", write=True)
    result = get_ports().reader.read(document_id, kind)
    if result is None:
        return None
    row = PolicySuggestion.objects.create(
        document_id=document_id,
        document_kind=kind,
        reader=result.reader,
        payload_ciphertext=_encode(result.fields),
        matched_policy_id=policy_id,
        created_by=audit.actor_id,
    )
    record_audit(
        audit,
        "suggest",
        "insurance_suggestion",
        row.id,
        after={"kind": kind, "reader": result.reader},
    )
    return row  # type: ignore[no-any-return]


def list_pending(actor: Actor) -> list[dict[str, Any]]:
    access.require_owner(actor)
    return [
        suggestion_json(r)
        for r in PolicySuggestion.objects.filter(status="pending").order_by("-created_at")
    ]


def _row(suggestion_id: uuid.UUID) -> PolicySuggestion:
    row = PolicySuggestion.objects.filter(id=suggestion_id).first()
    if row is None:
        raise errors.NotFound("No such suggestion.")
    if row.status != "pending":
        raise errors.Conflict("This suggestion was already confirmed or dismissed.")
    return row  # type: ignore[no-any-return]


@transaction.atomic
def confirm(
    actor: Actor,
    audit: AuditActor,
    suggestion_id: uuid.UUID,
    data: dict[str, Any],
    now: dt.datetime,
    today: dt.date,
) -> dict[str, Any]:
    """Save through the manual-entry services, using the fields the owner confirmed or corrected."""
    access.require_owner(actor)
    row = _row(suggestion_id)
    kind = row.document_kind
    result: dict[str, Any]
    if kind == "policy_schedule":
        payload = {**data, "document_ids": [row.document_id]}
        policy, warnings = policies.create(actor, audit, payload)
        row.matched_policy_id = policy.id
        result = {"policy_id": str(policy.id), "warnings": warnings}
    elif kind == "yearly_statement":
        if row.matched_policy_id is None and not data.get("policy_id"):
            raise errors.Invalid("Choose the policy this statement belongs to.")
        pid = row.matched_policy_id or data["policy_id"]
        value = values.add(
            actor,
            audit,
            pid,
            {
                "value_kind": data.get("value_kind", "fund"),
                "amount": Decimal(str(data["amount"])),
                "as_of_date": data["as_of_date"],
                "source": "annual_statement",
                "document_id": row.document_id,
            },
            today,
        )
        row.matched_policy_id = pid
        result = {"policy_id": str(pid), "value_id": str(value.id)}
    else:
        pid = row.matched_policy_id or data.get("policy_id")
        if pid is None:
            raise errors.Invalid("Choose the policy this notice belongs to.")
        changes = {k: v for k, v in data.items() if k != "policy_id"}
        policy = policies.update(actor, audit, pid, changes)
        row.matched_policy_id = policy.id
        result = {"policy_id": str(policy.id)}
    row.status, row.decided_at, row.decided_by = "confirmed", now, actor.person_id
    row.save(update_fields=["status", "decided_at", "decided_by", "matched_policy_id"])
    record_audit(audit, "confirm_suggestion", "insurance_suggestion", row.id)
    return result


@transaction.atomic
def dismiss(
    actor: Actor, audit: AuditActor, suggestion_id: uuid.UUID, now: dt.datetime
) -> PolicySuggestion:
    access.require_owner(actor)
    row = _row(suggestion_id)
    row.status, row.decided_at, row.decided_by = "dismissed", now, actor.person_id
    row.save(update_fields=["status", "decided_at", "decided_by"])
    record_audit(audit, "dismiss_suggestion", "insurance_suggestion", row.id)
    return row
