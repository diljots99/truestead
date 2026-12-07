"""Policy events: lapse confirmation, revival, maturity, surrender and the rest (US2, US3).

Lapse is never assumed. It is an owner-confirmed event with the insurer's notice or the owner's
statement. Closing events are terminal; a mistaken one is corrected by voiding the policy.
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from django.db import DatabaseError, transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.identity.application.membership import Actor
from pfm.insurance.application import access, errors, events_out, state, values
from pfm.insurance.application.ports import get_ports
from pfm.insurance.domain.types import CLOSING_EVENTS, EVENT_KINDS
from pfm.insurance.infrastructure.models import PolicyEvent

PROCEEDS = {"matured", "surrendered", "survival_benefit", "partial_withdrawal"}


def event_json(e: PolicyEvent) -> dict[str, Any]:
    return {
        "id": str(e.id),
        "policy_id": str(e.policy_id),
        "kind": e.kind,
        "occurred_on": e.occurred_on,
        "amount": None if e.amount is None else f"{e.amount:.2f}",
        "entry_id": None if e.entry_id is None else str(e.entry_id),
        "notice_document_id": None if e.notice_document_id is None else str(e.notice_document_id),
        "successor_policy_id": None
        if e.successor_policy_id is None
        else str(e.successor_policy_id),
        "notes": e.notes,
    }


def list_events(actor: Actor, policy_id: uuid.UUID) -> list[dict[str, Any]]:
    policy, _ = access.require(actor, policy_id, "details")
    return [
        event_json(e)
        for e in PolicyEvent.objects.filter(policy=policy).order_by("occurred_on", "created_at")
    ]


@transaction.atomic
def record(
    actor: Actor, audit: AuditActor, policy_id: uuid.UUID, data: dict[str, Any], today: dt.date
) -> tuple[PolicyEvent, dict[str, Any]]:
    """Record an event. Returns it and extra facts (the difference from the stated value)."""
    policy, _ = access.require(actor, policy_id, "details", write=True)
    kind = data["kind"]
    if kind not in EVENT_KINDS or kind == "renewed":
        raise errors.Invalid("Choose a policy event from the list.")
    if kind in ("lapse_confirmed", "revived") or kind in CLOSING_EVENTS:
        access.require_owner(actor)
    current = state.policy_status(policy, today)
    if current in ("matured", "surrendered", "cancelled"):
        raise errors.Conflict("This policy is closed, so no later event can be recorded.")
    on = data["occurred_on"]
    if kind == "lapse_confirmed":
        if current == "lapsed":
            raise errors.Conflict("This policy is already recorded as lapsed.")
        if not data.get("notice_document_id") and not data.get("confirmed_by_statement"):
            raise errors.Invalid(
                "Attach the insurer's notice, or confirm from the insurer's statement, "
                "before recording a lapse."
            )
    if kind == "revived" and current != "lapsed":
        raise errors.Invalid("Only a lapsed policy can be revived.")
    if data.get("notice_document_id"):
        get_ports().documents.link(data["notice_document_id"], policy.id)
    amount: Decimal | None = data.get("amount")
    entry_id = data.get("entry_id")
    ports = get_ports()
    if entry_id is not None:
        entry = ports.ledger.get_entry(entry_id)
        if entry is None or not entry.posted:
            raise errors.Invalid("Choose a posted payment from your records.")
        amount = amount if amount is not None else entry.amount
    if (
        kind in PROCEEDS
        and entry_id is None
        and amount is None
        and kind in ("matured", "surrendered")
    ):
        amount = None  # proceeds not yet received: the event stands, the difference stays Unknown
    try:
        event = PolicyEvent.objects.create(
            policy=policy,
            kind=kind,
            occurred_on=on,
            amount=amount,
            entry_id=entry_id,
            notice_document_id=data.get("notice_document_id"),
            notes=data.get("notes"),
            created_by=audit.actor_id,
        )
    except DatabaseError as exc:
        raise errors.Conflict("This policy is closed, so no later event can be recorded.") from exc
    extra: dict[str, Any] = {}
    if policy.treatment == "savings" and policy.ledger_account_id:
        stated = values.latest_on(policy, on)
        if kind in PROCEEDS and entry_id is not None and amount is not None:
            cost = ports.ledger.account_balance(policy.ledger_account_id, on)
            portion = cost if kind in CLOSING_EVENTS else min(cost, amount)
            ports.ledger.post_policy_proceeds(policy.ledger_account_id, entry_id, portion, amount)
        if kind == "revived" and entry_id is not None:
            ports.ledger.reclassify_to_policy_asset(entry_id, policy.ledger_account_id)
        if kind in PROCEEDS and amount is not None:
            extra["difference_from_stated"] = (
                None if stated is None else f"{amount - stated.amount:.2f}"
            )
            extra["stated_value"] = None if stated is None else f"{stated.amount:.2f}"
        if (
            kind in CLOSING_EVENTS
            and ports.ledger.account_balance(policy.ledger_account_id, on) == 0
        ):
            ports.ledger.close_account(policy.ledger_account_id)
    elif kind == "revived" and entry_id is not None:
        pass  # a protection revival payment stays spending, like a premium
    if kind in CLOSING_EVENTS:
        ports.obligations.cancel_alerts(f"{policy.id}:")
        events_out.publish_after_commit(events_out.PolicyClosed(policy.id, kind))
    if kind in ("lapse_confirmed", "revived"):
        events_out.publish_after_commit(
            events_out.PolicyStatusChanged(policy.id, state.policy_status(policy, today))
        )
    record_audit(
        audit,
        kind,
        "insurance_policy",
        policy.id,
        after={"event": str(event.id), "on": on.isoformat()},
    )
    return event, extra
