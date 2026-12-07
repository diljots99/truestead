"""Claims and reimbursements (US6, research R8, R9).

A reimbursement claim posts a receivable from insurers against the expense it covers; settlement
clears it and any disallowed part is written back as spending. Cashless claims never touch the
ledger but reduce the remaining cover.
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.identity.application.membership import Actor
from pfm.insurance.application import access, errors, events_out, identifiers
from pfm.insurance.application.ports import get_ports
from pfm.insurance.domain import claims as rules
from pfm.insurance.domain.types import RuleError
from pfm.insurance.infrastructure.models import (
    Claim,
    ClaimEvent,
    ClaimExpenseLink,
    Policy,
)


def _facts(claim: Claim) -> rules.ClaimFact:
    events = tuple(
        rules.ClaimEventFact(e.kind, e.occurred_on, e.amount)
        for e in ClaimEvent.objects.filter(claim=claim).order_by("occurred_on", "created_at")
    )
    return rules.ClaimFact(
        str(claim.id),
        claim.claim_kind,
        claim.event_date,
        claim.claimed_amount,
        claim.insurer_paid_amount,
        events,
    )


def claim_json(claim: Claim) -> dict[str, Any]:
    facts = _facts(claim)
    settled = [e for e in facts.events if e.kind == "settled" and e.amount is not None]
    settled_amount = settled[-1].amount if settled else None
    return {
        "id": str(claim.id),
        "policy_id": str(claim.policy_id),
        "person_id": None if claim.person_id is None else str(claim.person_id),
        "asset_id": None if claim.asset_id is None else str(claim.asset_id),
        "event_date": claim.event_date,
        "claim_kind": claim.claim_kind,
        "provider_name": claim.provider_name,
        "claimed_amount": f"{claim.claimed_amount:.2f}",
        "insurer_paid_amount": None
        if claim.insurer_paid_amount is None
        else f"{claim.insurer_paid_amount:.2f}",
        "reference_last4": claim.claim_reference_last4,
        "status": rules.status(facts.events),
        "settled_amount": None if settled_amount is None else f"{settled_amount:.2f}",
        "out_of_pocket": None
        if settled_amount is None
        else f"{rules.deduction(claim.claimed_amount, settled_amount):.2f}",
        "events": [
            {
                "id": str(e.id),
                "kind": e.kind,
                "occurred_on": e.occurred_on,
                "amount": None if e.amount is None else f"{e.amount:.2f}",
                "deduction_amount": None
                if e.deduction_amount is None
                else f"{e.deduction_amount:.2f}",
                "deduction_reason": e.deduction_reason,
            }
            for e in ClaimEvent.objects.filter(claim=claim).order_by("occurred_on", "created_at")
        ],
    }


def _scope(actor: Actor, policy: Policy) -> str:
    if (
        actor.is_owner
        or actor.person_id == policy.proposer_person_id
        or access.has_grant_area(actor, policy.id, "claims")
    ):
        return "all"
    return "own"


def _held_assets(actor: Actor) -> set[uuid.UUID]:
    ports = get_ports()
    return {a.id for a in ports.assets.list_assets() if a.holder_person_id == actor.person_id}


def visible_claims(actor: Actor, policy_id: uuid.UUID | None = None) -> list[Claim]:
    out: list[Claim] = []
    held = None
    for policy in access.visible_policies(actor):
        if policy_id and policy.id != policy_id:
            continue
        vis = access.visibility_map(actor).get(policy.id)
        if vis is None or not vis.can("claims"):
            continue
        scope = _scope(actor, policy)
        for c in Claim.objects.filter(policy=policy).order_by("-event_date"):
            if scope == "all":
                out.append(c)
                continue
            if held is None:
                held = _held_assets(actor)
            if c.person_id == actor.person_id or (c.asset_id is not None and c.asset_id in held):
                out.append(c)
    return out


def list_claims(actor: Actor, policy_id: uuid.UUID | None = None) -> list[dict[str, Any]]:
    return [claim_json(c) for c in visible_claims(actor, policy_id)]


def get(actor: Actor, claim_id: uuid.UUID) -> dict[str, Any]:
    for c in visible_claims(actor):
        if c.id == claim_id:
            return claim_json(c)
    raise errors.NotFound("No such claim.")


def _claim(actor: Actor, claim_id: uuid.UUID, *, write: bool) -> Claim:
    claim = Claim.objects.filter(id=claim_id).select_related("policy").first()
    if claim is None:
        raise errors.NotFound("No such claim.")
    if claim.id not in {c.id for c in visible_claims(actor, claim.policy_id)}:
        raise errors.NotFound("No such claim.")
    access.require(actor, claim.policy_id, "claims", write=write)
    return claim  # type: ignore[no-any-return]


@transaction.atomic
def log(actor: Actor, audit: AuditActor, data: dict[str, Any]) -> Claim:
    policy, _ = access.require(actor, data["policy_id"], "claims", write=True)
    if data.get("person_id") and data.get("asset_id"):
        raise errors.Invalid("A claim is about a person or an asset, not both.")
    amount: Decimal = data["claimed_amount"]
    if data["claim_kind"] == "cashless" and data.get("insurer_paid_amount") is None:
        raise errors.Invalid("Enter the amount the insurer paid the hospital or workshop.")
    claim = Claim(
        policy=policy,
        person_id=data.get("person_id"),
        asset_id=data.get("asset_id"),
        event_date=data["event_date"],
        claim_kind=data["claim_kind"],
        provider_name=data.get("provider_name"),
        claimed_amount=amount,
        insurer_paid_amount=data.get("insurer_paid_amount"),
        created_by=audit.actor_id,
    )
    if data.get("claim_reference"):
        claim.claim_reference_ciphertext, claim.claim_reference_last4, _ = identifiers.protect(
            identifiers.CLAIM, data["claim_reference"]
        )
    claim.save()
    ClaimEvent.objects.create(
        claim=claim,
        kind="filed",
        occurred_on=data["event_date"],
        amount=amount,
        created_by=audit.actor_id,
    )
    if claim.claim_kind == "reimbursement":
        links = data.get("expense_links", [])
        for item in links:
            _link(claim, item["entry_id"], item["amount"])
        entry = get_ports().ledger.post_claim_receivable(claim.id, claim.event_date, amount)
        claim.receivable_posted_entry_id = entry
        claim.save(update_fields=["receivable_posted_entry_id"])
    record_audit(
        audit,
        "file_claim",
        "insurance_claim",
        claim.id,
        after={"kind": claim.claim_kind, "amount": str(amount)},
    )
    return claim


def _link(claim: Claim, entry_id: uuid.UUID, amount: Decimal) -> None:
    entry = get_ports().ledger.get_entry(entry_id)
    if entry is None or not entry.posted:
        raise errors.Invalid("Link a posted expense from your records.")
    already = sum(
        (
            link.amount
            for link in ClaimExpenseLink.objects.filter(entry_id=entry_id).exclude(claim=claim)
        ),
        Decimal(0),
    )
    if amount <= 0 or amount + already > entry.amount:
        raise errors.Invalid(
            "The linked amount cannot be more than the expense, counting other claims that use it."
        )
    ClaimExpenseLink.objects.update_or_create(
        claim=claim, entry_id=entry_id, defaults={"amount": amount, "tenant_id": claim.tenant_id}
    )


@transaction.atomic
def link_expense(
    actor: Actor, audit: AuditActor, claim_id: uuid.UUID, entry_id: uuid.UUID, amount: Decimal
) -> Claim:
    claim = _claim(actor, claim_id, write=True)
    _link(claim, entry_id, amount)
    record_audit(
        audit,
        "link_expense",
        "insurance_claim",
        claim.id,
        after={"entry": str(entry_id), "amount": str(amount)},
    )
    return claim


@transaction.atomic
def add_event(
    actor: Actor, audit: AuditActor, claim_id: uuid.UUID, data: dict[str, Any]
) -> ClaimEvent:
    claim = _claim(actor, claim_id, write=True)
    kind = data["kind"]
    status = rules.status(_facts(claim).events)
    if status in ("closed",):
        raise errors.Conflict("This claim is closed.")
    try:
        rules.check_event(
            kind,
            claim.claimed_amount,
            data.get("amount"),
            data.get("deduction_reason"),
            data.get("settlement_entry_id") is not None,
            claim.claim_kind,
        )
    except RuleError as exc:
        raise errors.Invalid(str(exc)) from exc
    ports = get_ports()
    amount: Decimal | None = data.get("amount")
    deduction: Decimal | None = None
    writeback = None
    if kind == "settled" and claim.claim_kind == "reimbursement":
        entry = ports.ledger.get_entry(data["settlement_entry_id"])
        if entry is None or not entry.posted:
            raise errors.Invalid("Choose the posted bank credit that the insurer paid.")
        assert amount is not None
        if amount > entry.amount:
            raise errors.Invalid("The settled amount is more than the bank credit.")
        ports.ledger.post_claim_settlement(
            claim.id, data["settlement_entry_id"], amount, data["occurred_on"]
        )
        deduction = rules.deduction(claim.claimed_amount, amount)
        if deduction > 0:
            if not (data.get("deduction_reason") or "").strip():
                raise errors.Invalid("Say why part of the claim was not paid.")
            writeback = ports.ledger.post_claim_writeback(claim.id, deduction, data["occurred_on"])
    if kind == "rejected" and claim.claim_kind == "reimbursement":
        deduction = claim.claimed_amount
        writeback = ports.ledger.post_claim_writeback(claim.id, deduction, data["occurred_on"])
    event = ClaimEvent.objects.create(
        claim=claim,
        kind=kind,
        occurred_on=data["occurred_on"],
        amount=amount,
        deduction_amount=deduction,
        deduction_reason=data.get("deduction_reason"),
        settlement_entry_id=data.get("settlement_entry_id"),
        writeback_entry_id=writeback,
        document_id=data.get("document_id"),
        created_by=audit.actor_id,
    )
    if kind == "settled":
        events_out.publish_after_commit(events_out.ClaimSettled(claim.id, claim.policy_id))
    record_audit(
        audit, f"claim_{kind}", "insurance_claim", claim.id, after={"event": str(event.id)}
    )
    return event  # type: ignore[no-any-return]


def remaining_cover(policy: Policy, today: dt.date) -> dict[str, Any]:
    term_claims = Claim.objects.filter(policy=policy)
    facts = [_facts(c) for c in term_claims]
    left = rules.remaining_cover(policy.sum_assured, policy.no_claim_bonus_amount, facts)
    return {
        "policy_id": str(policy.id),
        "remaining": None if left is None else f"{left:.2f}",
        "includes_bonus": bool(policy.no_claim_bonus_amount),
        "shared": policy.policy_type == "health_floater",
    }
