"""Policies: create, change, void, list and read (US1). One row per term (research R3)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from django.db import DatabaseError, transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.clock import get_clock, household_today
from pfm.common.ids import uuid7
from pfm.identity.application.membership import Actor, current_tenant
from pfm.insurance.application import access, errors, identifiers, premiums, settings, state
from pfm.insurance.application.ports import ObligationSpec, get_ports
from pfm.insurance.domain import policy as rules
from pfm.insurance.domain.types import RuleError
from pfm.insurance.infrastructure.models import (
    Policy,
    PolicyAsset,
    PolicyDocument,
    PolicyInsured,
    PolicyNominee,
    PolicyRider,
    PolicySubLimit,
    PolicyWaitingPeriod,
    PremiumSchedule,
)

SCALARS = (
    "policy_type",
    "provider_kind",
    "condition_text",
    "insurer_name",
    "plan_name",
    "proposer_person_id",
    "original_start_date",
    "term_start_date",
    "term_end_date",
    "renewal_date",
    "policy_term_years",
    "premium_paying_term_years",
    "sum_assured",
    "deductible",
    "co_pay_percent",
    "room_rent_limit_text",
    "no_claim_bonus_percent",
    "no_claim_bonus_amount",
    "exclusions_text",
    "grace_period_days",
    "illustrated_maturity_amount",
    "illustrated_maturity_date",
    "notes",
)


def today() -> dt.date:
    return household_today(current_tenant().time_zone)


def _domain(data: dict[str, Any]) -> str:
    try:
        return rules.validate_policy(
            policy_type=data["policy_type"],
            provider_kind=data.get("provider_kind", "self_paid"),
            condition_text=data.get("condition_text"),
            term_start=data.get("term_start_date"),
            term_end=data.get("term_end_date"),
            sum_assured=data.get("sum_assured"),
            currency=(data.get("premium") or {}).get("currency", "INR"),
        )
    except RuleError as exc:
        raise errors.Invalid(str(exc)) from exc


def _apply_children(
    policy: Policy, data: dict[str, Any], audit: AuditActor, marked_inferred: bool
) -> None:
    ports = get_ports()
    people = {p.id: p for p in ports.people.list_people()}
    if "insured" in data:
        PolicyInsured.objects.filter(policy=policy).delete()
        for item in data["insured"]:
            person = people.get(item["person_id"])
            if person is None and not any(
                a.get("asset_label") or a.get("asset_id") for a in data.get("assets", [])
            ):
                raise errors.Invalid("Choose people from this household as insured persons.")
            PolicyInsured.objects.create(
                policy=policy,
                person_id=item["person_id"],
                role=item.get("role", "insured_member"),
                continuity_date=item.get("continuity_date"),
                relationship_to_proposer=(person.relationship or "") if person else "",
            )
    if "nominees" in data:
        shares = [Decimal(str(n["share_percent"])) for n in data["nominees"]]
        try:
            rules.validate_nominee_shares(shares)
        except RuleError as exc:
            raise errors.Invalid(str(exc)) from exc
        PolicyNominee.objects.filter(policy=policy).delete()
        for item in data["nominees"]:
            row = PolicyNominee(
                policy=policy,
                person_id=item.get("person_id"),
                display_name=item["display_name"],
                relationship=item.get("relationship", ""),
                share_percent=Decimal(str(item["share_percent"])),
            )
            if item.get("identifier"):
                row.identifier_ciphertext, row.identifier_last4, row.identifier_index = (
                    identifiers.protect(identifiers.NOMINEE, item["identifier"])
                )
            row.save()
    for key, model, fields in (
        ("riders", PolicyRider, ("name", "sum_assured", "premium", "notes")),
        ("sub_limits", PolicySubLimit, ("label", "amount", "percent")),
        (
            "waiting_periods",
            PolicyWaitingPeriod,
            ("person_id", "kind", "label", "duration_value", "duration_unit"),
        ),
        ("assets", PolicyAsset, ("asset_id", "asset_label")),
    ):
        if key in data:
            model.objects.filter(policy=policy).delete()
            for item in data[key]:
                model.objects.create(policy=policy, **{f: item.get(f) for f in fields if f in item})
    for document_id in data.get("document_ids", []):
        ports.documents.link(document_id, policy.id)
        PolicyDocument.objects.get_or_create(
            policy=policy, document_id=document_id, defaults={"tenant_id": policy.tenant_id}
        )


def _schedule(policy: Policy, premium: dict[str, Any], predecessor: Policy | None) -> None:
    prior = PremiumSchedule.objects.filter(policy=predecessor).first() if predecessor else None
    reason = premium.get("change_reason")
    if prior is not None and prior.amount != premium["amount"] and not reason:
        reason = None  # a different premium may carry a reason; it is optional
    premiums.set_schedule(
        policy,
        amount=premium["amount"],
        frequency=premium["frequency"],
        first_due_date=premium["first_due_date"],
        payer=premium.get("default_payer_person_id"),
        payee_hint=premium.get("payee_hint"),
        change_reason=reason,
    )


@transaction.atomic
def create(
    actor: Actor, audit: AuditActor, data: dict[str, Any], *, predecessor: Policy | None = None
) -> tuple[Policy, list[str]]:
    """Add a policy term. Returns it and any warnings (a possible duplicate by number)."""
    people_ids = {p.id for p in get_ports().people.list_people()}
    if data["proposer_person_id"] not in people_ids:
        raise errors.Invalid("Choose a person from this household as the proposer.")
    if not actor.is_owner and actor.person_id != data["proposer_person_id"]:
        raise errors.Forbidden("Only the owner can add a policy for another person.")
    treatment = _domain(data)
    warnings: list[str] = []
    policy = Policy(
        id=uuid7(),
        predecessor=predecessor,
        treatment=treatment,
        fact_status="Confirmed" if actor.is_owner else "Inferred",
        created_by=audit.actor_id,
        **{k: data.get(k) for k in SCALARS if k in data},
    )
    if not policy.provider_kind:
        policy.provider_kind = "self_paid"
    if data.get("number"):
        for other in identifiers.find_by_number(data["number"]):
            if other.term_start_date == policy.term_start_date:
                raise errors.Conflict("A policy with this number and term is already recorded.")
            warnings.append("A policy with this number is already recorded for another term.")
            break
        identifiers.set_number(policy, data["number"])
    if policy.renewal_date is None and policy.term_end_date is not None:
        policy.renewal_date = policy.term_end_date + dt.timedelta(days=1)
    if treatment == "savings":
        holders = [policy.proposer_person_id]
        policy.ledger_account_id = (
            predecessor.ledger_account_id
            if predecessor and predecessor.ledger_account_id
            else get_ports().ledger.create_policy_asset_account(
                policy.id,
                f"{policy.insurer_name} {policy.plan_name or policy.policy_type.replace('_', ' ')}",
                holders,
            )
        )
    try:
        with transaction.atomic():
            policy.save(force_insert=True)
            _apply_children(policy, data, audit, not actor.is_owner)
            if data.get("premium"):
                _schedule(policy, data["premium"], predecessor)
    except DatabaseError as exc:
        raise errors.Invalid(_db_message(exc)) from exc
    record_audit(audit, "create", "insurance_policy", policy.id, after=summary(policy))
    return policy, warnings


def _db_message(exc: Exception) -> str:
    text = str(exc).splitlines()[0]
    if "nominee_shares" in text:
        return "Nominee shares must add up to exactly 100%."
    return "That could not be saved. Check the dates, amounts and cover terms."


def summary(policy: Policy) -> dict[str, Any]:
    return {
        "type": policy.policy_type,
        "insurer": policy.insurer_name,
        "last4": policy.number_last4,
        "sum_assured": None if policy.sum_assured is None else str(policy.sum_assured),
        "term_end": None if policy.term_end_date is None else policy.term_end_date.isoformat(),
    }


@transaction.atomic
def update(actor: Actor, audit: AuditActor, policy_id: uuid.UUID, data: dict[str, Any]) -> Policy:
    policy, vis = access.require(actor, policy_id, "details", write=True)
    if state.policy_status(policy, today()) in ("matured", "surrendered", "cancelled"):
        raise errors.Conflict(
            "This policy is closed. Void it and enter it again if it was a mistake."
        )
    before = summary(policy)
    merged = {**{k: getattr(policy, k) for k in SCALARS}, **data}
    treatment = _domain({**merged, "policy_type": policy.policy_type})
    if treatment != policy.treatment:
        raise errors.Invalid("The policy type cannot change between protection and savings.")
    for key in SCALARS:
        if key in data and key != "policy_type":
            setattr(policy, key, data[key])
    if "number" in data:
        identifiers.set_number(policy, data["number"])
    if access.is_grantee_write(actor, vis, "details"):
        policy.fact_status = "Inferred"
    try:
        with transaction.atomic():
            policy.save()
            _apply_children(policy, data, audit, False)
            if data.get("premium"):
                _schedule(policy, data["premium"], policy.predecessor)
    except DatabaseError as exc:
        raise errors.Invalid(_db_message(exc)) from exc
    record_audit(
        audit, "update", "insurance_policy", policy.id, before=before, after=summary(policy)
    )
    return policy


@transaction.atomic
def void(actor: Actor, audit: AuditActor, policy_id: uuid.UUID, reason: str) -> Policy:
    """A policy entered in error is voided, never deleted; history stays in the audit log."""
    policy, _ = access.require(actor, policy_id, "details", write=True)
    access.require_owner(actor)
    if not reason.strip():
        raise errors.Invalid("Say why this policy is being voided.")
    if policy.void_reason:
        raise errors.Conflict("This policy is already voided.")
    policy.void_reason = reason.strip()
    policy.save(update_fields=["void_reason"])
    get_ports().obligations.cancel_alerts(f"{policy.id}:")
    record_audit(audit, "void", "insurance_policy", policy.id, after={"reason": policy.void_reason})
    return policy


def list_for(
    actor: Actor,
    *,
    status: str | None = None,
    policy_type: str | None = None,
    person_id: uuid.UUID | None = None,
) -> list[Policy]:
    rows = access.visible_policies(actor)
    now = today()
    out = []
    for p in rows:
        if policy_type and p.policy_type != policy_type:
            continue
        if person_id and not PolicyInsured.objects.filter(policy=p, person_id=person_id).exists():
            continue
        if status and state.policy_status(p, now) != status:
            continue
        out.append(p)
    return out


def obligation_spec(
    policy: Policy, due_date: dt.date, amount: Decimal, kind: str = "insurance_premium"
) -> ObligationSpec:
    offsets = tuple(settings.get().renewal_reminder_days or (30, 7))
    return ObligationSpec(
        f"{policy.insurer_name} {policy.policy_type.replace('_', ' ')}",
        kind,
        due_date,
        amount,
        None,
        offsets,
        f"insurance_policy:{policy.id}",
    )


def clock_now() -> dt.datetime:
    return get_clock().now()
