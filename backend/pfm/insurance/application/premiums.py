"""Premium schedules, dues and payments (US2, research R5).

A premium is paid only by a `PremiumPayment` that references a posted ledger entry; the database
enforces it. Nothing here marks a premium paid on the owner's say-so alone.
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.identity.application.membership import Actor
from pfm.insurance.application import access, errors, events_out, settings, state
from pfm.insurance.application.ports import ObligationSpec, get_ports
from pfm.insurance.domain import premiums as rules
from pfm.insurance.domain.types import RuleError
from pfm.insurance.infrastructure.models import (
    Policy,
    PremiumDue,
    PremiumPayment,
    PremiumSchedule,
)


def grace_days(policy: Policy) -> int | None:
    if policy.grace_period_days is not None:
        return policy.grace_period_days
    default = settings.get().default_grace_days_by_type.get(policy.policy_type)
    return int(default) if default is not None else None


@transaction.atomic
def set_schedule(
    policy: Policy,
    *,
    amount: Decimal,
    frequency: str,
    first_due_date: dt.date,
    payer: uuid.UUID | None,
    payee_hint: str | None,
    change_reason: str | None,
) -> PremiumSchedule:
    """Save the schedule and generate the dues of the term. Paid dues are never touched."""
    try:
        specs = rules.generate_dues(
            frequency=frequency,
            first_due=first_due_date,
            amount=amount,
            term_end=policy.term_end_date,
            grace_days=grace_days(policy),
            premium_paying_years=policy.premium_paying_term_years,
        )
    except RuleError as exc:
        raise errors.Invalid(str(exc)) from exc
    schedule, _ = PremiumSchedule.objects.update_or_create(
        policy=policy,
        defaults=dict(
            amount=amount,
            frequency=frequency,
            first_due_date=first_due_date,
            default_payer_person_id=payer,
            payee_hint=payee_hint,
            change_reason=change_reason,
            tenant_id=policy.tenant_id,
        ),
    )
    keep = {s.due_date for s in specs}
    for due in PremiumDue.objects.filter(policy=policy):
        if due.due_date not in keep and not PremiumPayment.objects.filter(due=due).exists():
            due.delete()
    for spec in specs:
        PremiumDue.objects.update_or_create(
            policy=policy,
            due_date=spec.due_date,
            defaults=dict(
                amount=spec.amount,
                grace_end_date=spec.grace_end_date,
                period_label=spec.period_label,
                tenant_id=policy.tenant_id,
            )
            if not PremiumPayment.objects.filter(
                due__policy=policy, due__due_date=spec.due_date
            ).exists()
            else dict(grace_end_date=spec.grace_end_date, period_label=spec.period_label),
        )
    ports = get_ports()
    for due in PremiumDue.objects.filter(policy=policy).order_by("due_date"):
        if not state.is_paid(due) and due.skipped_reason is None:
            ports.obligations.upsert_obligation(obligation_spec(policy, due))
    return schedule  # type: ignore[no-any-return]


def obligation_spec(policy: Policy, due: PremiumDue) -> ObligationSpec:
    """What the obligations module is told about a due: no policy number, only the label."""
    offsets = tuple(settings.get().renewal_reminder_days or (30, 7))
    return ObligationSpec(
        f"{policy.insurer_name} {policy.policy_type.replace('_', ' ')} premium",
        "insurance_premium",
        due.due_date,
        due.amount,
        None,
        offsets,
        f"insurance_due:{due.id}",
    )


def due_json(due: PremiumDue, today: dt.date) -> dict[str, Any]:
    paid = state.paid_amount(due)
    if due.skipped_reason is not None:
        status = "skipped"
    elif paid >= due.amount:
        status = "paid"
    elif due.due_date > today:
        status = "upcoming"
    elif due.grace_end_date is not None and today > due.grace_end_date:
        status = "may_have_lapsed"
    else:
        status = "in_grace" if due.grace_end_date is not None else "overdue"
    return {
        "id": str(due.id),
        "policy_id": str(due.policy_id),
        "period_label": due.period_label,
        "due_date": due.due_date,
        "amount": f"{due.amount:.2f}",
        "paid_amount": f"{paid:.2f}",
        "grace_end_date": due.grace_end_date,
        "status": status,
        "skipped_reason": due.skipped_reason,
        "payments": [
            {
                "id": str(p.id),
                "entry_id": str(p.entry_id),
                "amount": f"{p.amount:.2f}",
                "payer_person_id": str(p.payer_person_id),
                "matched_by": p.matched_by,
                "voided": p.voided_at is not None,
                "void_reason": p.void_reason,
            }
            for p in PremiumPayment.objects.filter(due=due).order_by("created_at")
        ],
    }


def list_dues(actor: Actor, policy_id: uuid.UUID, today: dt.date) -> dict[str, Any]:
    policy, _ = access.require(actor, policy_id, "premiums")
    schedule = PremiumSchedule.objects.filter(policy=policy).first()
    prior = (
        PremiumSchedule.objects.filter(policy=policy.predecessor).first()
        if policy.predecessor_id
        else None
    )
    change = None
    if schedule and prior and prior.amount != schedule.amount:
        change = {
            "old_amount": f"{prior.amount:.2f}",
            "new_amount": f"{schedule.amount:.2f}",
            "reason": schedule.change_reason,
        }
    return {
        "schedule": None
        if schedule is None
        else {
            "amount": f"{schedule.amount:.2f}",
            "frequency": schedule.frequency,
            "first_due_date": schedule.first_due_date,
        },
        "change": change,
        "dues": [
            due_json(d, today)
            for d in PremiumDue.objects.filter(policy=policy).order_by("due_date")
        ],
    }


def _due(actor: Actor, due_id: uuid.UUID, *, write: bool) -> tuple[PremiumDue, Policy]:
    due = PremiumDue.objects.filter(id=due_id).select_related("policy").first()
    if due is None:
        raise errors.NotFound("No such premium.")
    policy, _ = access.require(actor, due.policy_id, "premiums", write=write)
    return due, policy


def proposals(actor: Actor, due_id: uuid.UUID) -> list[dict[str, Any]]:
    """Posted payments that look like this premium, each with the reason it was suggested."""
    due, policy = _due(actor, due_id, write=False)
    cfg = settings.get()
    window = (
        due.due_date - dt.timedelta(days=cfg.match_window_days),
        due.due_date + dt.timedelta(days=cfg.match_window_days),
    )
    taken = set(PremiumPayment.objects.filter(voided_at=None).values_list("entry_id", flat=True))
    schedule = PremiumSchedule.objects.filter(policy=policy).first()
    text = (
        schedule.payee_hint if schedule and schedule.payee_hint else policy.insurer_name
    ).lower()
    out = []
    for entry in get_ports().ledger.candidate_entries(
        window, text, due.amount - state.paid_amount(due), cfg.match_tolerance_amount
    ):
        if entry.id in taken:
            continue
        days = abs((entry.entry_date - due.due_date).days)
        reasons = ["the amount matches", f"{days} day{'s' if days != 1 else ''} from the due date"]
        if text and text in entry.description.lower():
            reasons.insert(0, "the payee text matches")
        out.append(
            {
                "entry_id": str(entry.id),
                "entry_date": entry.entry_date,
                "description": entry.description,
                "amount": f"{entry.amount:.2f}",
                "reason": ", ".join(reasons),
            }
        )
    return out


@transaction.atomic
def match(
    actor: Actor,
    audit: AuditActor,
    due_id: uuid.UUID,
    *,
    entry_id: uuid.UUID,
    amount: Decimal | None = None,
    payer_person_id: uuid.UUID | None = None,
    matched_by: str = "owner",
) -> PremiumPayment:
    due, policy = _due(actor, due_id, write=True)
    ports = get_ports()
    entry = ports.ledger.get_entry(entry_id)
    if entry is None or not entry.posted:
        raise errors.Invalid(
            "Choose a posted payment. A premium is paid only by a payment in your records."
        )
    if PremiumPayment.objects.filter(due=due, entry_id=entry_id, voided_at=None).exists():
        raise errors.Conflict("That payment is already matched to this premium.")
    remaining = due.amount - state.paid_amount(due)
    amount = amount if amount is not None else min(remaining, entry.amount)
    if amount <= 0 or amount > entry.amount:
        raise errors.Invalid("The matched amount must be above zero and no more than the payment.")
    schedule = PremiumSchedule.objects.filter(policy=policy).first()
    payer = (
        payer_person_id
        or (schedule.default_payer_person_id if schedule else None)
        or policy.proposer_person_id
    )
    payment = PremiumPayment.objects.create(
        due=due,
        entry_id=entry_id,
        amount=amount,
        payer_person_id=payer,
        matched_by=matched_by,
        created_by=audit.actor_id,
    )
    if policy.treatment == "savings" and policy.ledger_account_id:
        ports.ledger.reclassify_to_policy_asset(entry_id, policy.ledger_account_id)
    ports.obligations.cancel_alerts(f"{policy.id}:{due.id}:")
    record_audit(
        audit,
        "match",
        "insurance_premium_payment",
        payment.id,
        after={"due": str(due.id), "entry": str(entry_id), "amount": str(amount)},
    )
    events_out.publish_after_commit(events_out.PremiumMatched(policy.id, due.id, payment.id))
    return payment  # type: ignore[no-any-return]


@transaction.atomic
def void_payment(
    actor: Actor, audit: AuditActor, payment_id: uuid.UUID, reason: str, now: dt.datetime
) -> PremiumPayment:
    payment = PremiumPayment.objects.filter(id=payment_id).select_related("due").first()
    if payment is None:
        raise errors.NotFound("No such payment.")
    access.require(actor, payment.due.policy_id, "premiums", write=True)
    if payment.voided_at is not None:
        raise errors.Conflict("That match is already voided.")
    if not reason.strip():
        raise errors.Invalid("Say why this match was wrong.")
    payment.voided_at, payment.void_reason = now, reason.strip()
    payment.save(update_fields=["voided_at", "void_reason"])
    record_audit(
        audit,
        "void",
        "insurance_premium_payment",
        payment.id,
        after={"reason": payment.void_reason},
    )
    return payment  # type: ignore[no-any-return]


@transaction.atomic
def set_skipped(
    actor: Actor, audit: AuditActor, due_id: uuid.UUID, reason: str | None
) -> PremiumDue:
    """A premium holiday or paid-up policy: a skipped due raises no alerts."""
    due, policy = _due(actor, due_id, write=True)
    due.skipped_reason = reason.strip() if reason and reason.strip() else None
    due.save(update_fields=["skipped_reason"])
    if due.skipped_reason is not None:
        get_ports().obligations.cancel_alerts(f"{policy.id}:{due.id}:")
    record_audit(
        audit,
        "skip" if due.skipped_reason else "unskip",
        "insurance_premium_due",
        due.id,
        after={"reason": due.skipped_reason},
    )
    return due
