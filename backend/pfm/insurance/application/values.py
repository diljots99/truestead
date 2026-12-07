"""Stated values of savings and unit-linked policies (US5, R10): evidence, never a balance."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.identity.application.membership import Actor
from pfm.insurance.application import access, errors, settings
from pfm.insurance.application.ports import get_ports
from pfm.insurance.domain import values as rules
from pfm.insurance.infrastructure.models import Policy, PolicyValue


def stated(policy: Policy) -> list[rules.Stated]:
    return [
        rules.Stated(v.amount, v.as_of_date, v.value_kind, v.source)
        for v in PolicyValue.objects.filter(policy=policy)
    ]


def latest_on(policy: Policy, day: dt.date) -> rules.Stated | None:
    return rules.latest(stated(policy), day)


def cost_of(policy: Policy, today: dt.date) -> Decimal | None:
    if policy.ledger_account_id is None:
        return None
    return get_ports().ledger.account_balance(policy.ledger_account_id, today)


def value_json(policy: Policy, today: dt.date) -> dict[str, Any]:
    view = rules.view(
        stated(policy), cost_of(policy, today), today, settings.get().stale_value_months
    )
    latest = rules.latest(stated(policy), today)
    return {
        "policy_id": str(policy.id),
        "stated_value": None if view.amount is None else f"{view.amount:.2f}",
        "as_of_date": view.as_of_date,
        "status": "Unknown" if view.status == "unknown" else "Known",
        "stale": view.stale,
        "kind": None if latest is None else latest.kind,
        "source": None if latest is None else latest.source,
        "cost": None if view.cost is None else f"{view.cost:.2f}",
        "difference": None if view.difference is None else f"{view.difference:.2f}",
        "illustration": None
        if policy.illustrated_maturity_amount is None
        else {
            "label": "Insurer's illustration",
            "amount": f"{policy.illustrated_maturity_amount:.2f}",
            "date": policy.illustrated_maturity_date,
        },
        "history": [
            {
                "as_of_date": v.as_of_date,
                "amount": f"{v.amount:.2f}",
                "kind": v.kind,
                "source": v.source,
            }
            for v in sorted(stated(policy), key=lambda s: s.as_of_date, reverse=True)
        ],
    }


def get(actor: Actor, policy_id: uuid.UUID, today: dt.date) -> dict[str, Any]:
    policy, _ = access.require(actor, policy_id, "details")
    if policy.treatment != "savings":
        raise errors.Invalid("Only savings and unit-linked policies have a stated value.")
    return value_json(policy, today)


@transaction.atomic
def add(
    actor: Actor, audit: AuditActor, policy_id: uuid.UUID, data: dict[str, Any], today: dt.date
) -> PolicyValue:
    policy, _ = access.require(actor, policy_id, "details", write=True)
    if policy.treatment != "savings":
        raise errors.Invalid("Only savings and unit-linked policies have a stated value.")
    if data["as_of_date"] > today:
        raise errors.Invalid("A stated value cannot be dated in the future.")
    if data.get("document_id"):
        get_ports().documents.link(data["document_id"], policy.id)
    row = PolicyValue.objects.create(
        policy=policy,
        value_kind=data["value_kind"],
        amount=data["amount"],
        as_of_date=data["as_of_date"],
        source=data.get("source", "owner_entry"),
        document_id=data.get("document_id"),
        created_by=audit.actor_id,
    )
    get_ports().obligations.cancel_alerts(f"{policy.id}:stale:")
    record_audit(
        audit,
        "add_value",
        "insurance_policy",
        policy.id,
        after={"as_of": data["as_of_date"].isoformat()},
    )
    return row  # type: ignore[no-any-return]
