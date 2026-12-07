"""Renewals (US3): a new term linked to the previous one, carrying insured people and nominees."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common import fieldcrypt
from pfm.identity.application.membership import Actor
from pfm.insurance.application import access, errors, identifiers, policies, settings, state
from pfm.insurance.application.events_out import PolicyStatusChanged, publish_after_commit
from pfm.insurance.application.ports import get_ports
from pfm.insurance.domain import renewal as rules
from pfm.insurance.infrastructure.models import (
    Claim,
    Policy,
    PolicyAsset,
    PolicyEvent,
    PolicyInsured,
    PolicyNominee,
    PolicyRider,
    PolicySubLimit,
    PolicyWaitingPeriod,
    PremiumSchedule,
)

COPIED = (
    "policy_type",
    "provider_kind",
    "condition_text",
    "insurer_name",
    "plan_name",
    "proposer_person_id",
    "original_start_date",
    "policy_term_years",
    "premium_paying_term_years",
    "sum_assured",
    "deductible",
    "co_pay_percent",
    "room_rent_limit_text",
    "exclusions_text",
    "grace_period_days",
    "no_claim_bonus_percent",
    "no_claim_bonus_amount",
)


def carry_over(old: Policy) -> dict[str, Any]:
    """The renewal draft: insured, nominees, waiting periods and continuity dates carry over."""
    claimed = Claim.objects.filter(policy=old).exists()
    start, end = rules.next_term(old.term_start_date, old.term_end_date)
    data: dict[str, Any] = {k: getattr(old, k) for k in COPIED}
    data["term_start_date"], data["term_end_date"] = start, end
    data["no_claim_bonus_percent"] = rules.carry_no_claim_bonus(old.no_claim_bonus_percent, claimed)
    data["insured"] = [
        {"person_id": i.person_id, "role": i.role, "continuity_date": i.continuity_date}
        for i in PolicyInsured.objects.filter(policy=old)
    ]
    data["nominees"] = [
        {
            "person_id": n.person_id,
            "display_name": n.display_name,
            "relationship": n.relationship,
            "share_percent": n.share_percent,
            "identifier": None
            if n.identifier_ciphertext is None
            else fieldcrypt.unseal(identifiers.NOMINEE, bytes(n.identifier_ciphertext)),
        }
        for n in PolicyNominee.objects.filter(policy=old)
    ]
    data["waiting_periods"] = [
        {
            "person_id": w.person_id,
            "kind": w.kind,
            "label": w.label,
            "duration_value": w.duration_value,
            "duration_unit": w.duration_unit,
        }
        for w in PolicyWaitingPeriod.objects.filter(policy=old)
    ]
    data["riders"] = [
        {"name": r.name, "sum_assured": r.sum_assured, "premium": r.premium, "notes": r.notes}
        for r in PolicyRider.objects.filter(policy=old)
    ]
    data["sub_limits"] = [
        {"label": s.label, "amount": s.amount, "percent": s.percent}
        for s in PolicySubLimit.objects.filter(policy=old)
    ]
    data["assets"] = [
        {"asset_id": a.asset_id, "asset_label": a.asset_label}
        for a in PolicyAsset.objects.filter(policy=old)
    ]
    if old.number_ciphertext is not None:
        data["number"] = fieldcrypt.unseal(identifiers.NUMBER, bytes(old.number_ciphertext))
    schedule = PremiumSchedule.objects.filter(policy=old).first()
    if schedule and start is not None:
        data["premium"] = {
            "amount": schedule.amount,
            "frequency": schedule.frequency,
            "first_due_date": start,
            "default_payer_person_id": schedule.default_payer_person_id,
            "payee_hint": schedule.payee_hint,
        }
    return data


@transaction.atomic
def renew(
    actor: Actor, audit: AuditActor, policy_id: uuid.UUID, overrides: dict[str, Any], today: dt.date
) -> Policy:
    old, _ = access.require(actor, policy_id, "details", write=True)
    if state.policy_status(old, today) in ("matured", "surrendered", "cancelled", "lapsed"):
        raise errors.Conflict(
            "A closed or lapsed policy cannot be renewed. Add a new policy instead."
        )
    if state.renewed(old):
        raise errors.Conflict("This policy has already been renewed.")
    data = {**carry_over(old), **overrides}
    if "premium" in overrides:
        data["premium"] = {**carry_over(old).get("premium", {}), **overrides["premium"]}
    new, _warnings = policies.create(actor, audit, data, predecessor=old)
    PolicyEvent.objects.create(
        policy=old,
        kind="renewed",
        occurred_on=today,
        successor_policy_id=new.id,
        created_by=audit.actor_id,
    )
    get_ports().obligations.cancel_alerts(
        f"{old.id}:{old.renewal_date}:" if old.renewal_date else f"{old.id}:renewal"
    )
    record_audit(audit, "renew", "insurance_policy", old.id, after={"successor": str(new.id)})
    publish_after_commit(PolicyStatusChanged(old.id, state.policy_status(old, today)))
    return new


def upcoming(actor: Actor, today: dt.date, window_days: int = 120) -> list[dict[str, Any]]:
    """Policies whose renewal falls within the window (or has passed without renewal)."""
    rows = []
    for p in access.visible_policies(actor):
        status = state.policy_status(p, today)
        if (
            p.renewal_date is None
            or state.renewed(p)
            or status in ("matured", "surrendered", "cancelled", "lapsed")
        ):
            continue
        row = rules.renewal_row(str(p.id), p.renewal_date, today)
        if row.days_left > window_days:
            continue
        rows.append(
            {
                "policy_id": row.policy_id,
                "insurer_name": p.insurer_name,
                "policy_type": p.policy_type,
                "renewal_date": row.renewal_date,
                "days_left": row.days_left,
                "state": row.state,
                "reminder_days": settings.get().renewal_reminder_days,
            }
        )
    return sorted(rows, key=lambda r: r["renewal_date"])
