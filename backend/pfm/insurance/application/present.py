"""Policy responses, built from what the caller may see. Full numbers never appear here."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from pfm.insurance.application import state
from pfm.insurance.application.ports import get_ports
from pfm.insurance.domain import waiting_periods
from pfm.insurance.domain.access import Visibility
from pfm.insurance.domain.policy import CoverItem, totals_by_type
from pfm.insurance.domain.status import STATUS_LABELS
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


def money(value: Decimal | None) -> str | None:
    return None if value is None else format(value.quantize(Decimal("0.01")), "f")


def card(policy: Policy, today: dt.date, names: dict[Any, str] | None = None) -> dict[str, Any]:
    status = state.policy_status(policy, today)
    insured = list(PolicyInsured.objects.filter(policy=policy))
    return {
        "id": str(policy.id),
        "policy_type": policy.policy_type,
        "treatment": policy.treatment,
        "provider_kind": policy.provider_kind,
        "condition_text": policy.condition_text,
        "insurer_name": policy.insurer_name,
        "plan_name": policy.plan_name,
        "number_last4": policy.number_last4,
        "proposer_person_id": str(policy.proposer_person_id),
        "term_start_date": policy.term_start_date,
        "term_end_date": policy.term_end_date,
        "renewal_date": policy.renewal_date,
        "sum_assured": money(policy.sum_assured),
        "sum_assured_status": "Unknown" if policy.sum_assured is None else "Known",
        "status": status,
        "status_label": STATUS_LABELS[status],
        "fact_status": policy.fact_status,
        "voided": policy.void_reason is not None,
        "insured": [
            {"person_id": str(i.person_id), "name": (names or {}).get(i.person_id), "role": i.role}
            for i in insured
        ],
    }


def waiting(policy: Policy, today: dt.date) -> list[dict[str, Any]]:
    continuity = {
        i.person_id: i.continuity_date for i in PolicyInsured.objects.filter(policy=policy)
    }
    out = []
    for w in PolicyWaitingPeriod.objects.filter(policy=policy).order_by("kind", "id"):
        people = [w.person_id] if w.person_id else list(continuity) or [None]
        for person in people:
            v = waiting_periods.view(
                kind=w.kind,
                label=w.label,
                person_id=person,
                value=w.duration_value,
                unit=w.duration_unit,
                original_start=policy.original_start_date,
                continuity_date=continuity.get(person),
                today=today,
            )
            out.append(
                {
                    "id": str(w.id),
                    "kind": v.kind,
                    "label": v.label,
                    "person_id": None if v.person_id is None else str(v.person_id),
                    "starts_on": v.start,
                    "ends_on": v.ends_on,
                    "running": v.running,
                    "basis": v.basis,
                }
            )
    return out


def detail(policy: Policy, vis: Visibility, today: dt.date) -> dict[str, Any]:
    """Only the areas the caller may see; the nominee area is separate from details."""
    people = {p.id: p.name for p in get_ports().people.list_people()}
    out = card(policy, today, people)
    if vis.can("details"):
        out.update(
            {
                "original_start_date": policy.original_start_date,
                "policy_term_years": policy.policy_term_years,
                "premium_paying_term_years": policy.premium_paying_term_years,
                "deductible": money(policy.deductible),
                "co_pay_percent": None
                if policy.co_pay_percent is None
                else str(policy.co_pay_percent),
                "room_rent_limit_text": policy.room_rent_limit_text,
                "no_claim_bonus_percent": None
                if policy.no_claim_bonus_percent is None
                else str(policy.no_claim_bonus_percent),
                "no_claim_bonus_amount": money(policy.no_claim_bonus_amount),
                "exclusions_text": policy.exclusions_text,
                "grace_period_days": policy.grace_period_days,
                "illustrated_maturity": None
                if policy.illustrated_maturity_amount is None
                else {
                    "amount": money(policy.illustrated_maturity_amount),
                    "date": policy.illustrated_maturity_date,
                    "label": "Insurer's illustration",
                },
                "notes": policy.notes,
                "predecessor_id": None
                if policy.predecessor_id is None
                else str(policy.predecessor_id),
                "riders": [
                    {
                        "name": r.name,
                        "sum_assured": money(r.sum_assured),
                        "premium": money(r.premium),
                        "notes": r.notes,
                    }
                    for r in PolicyRider.objects.filter(policy=policy)
                ],
                "sub_limits": [
                    {
                        "label": s.label,
                        "amount": money(s.amount),
                        "percent": None if s.percent is None else str(s.percent),
                    }
                    for s in PolicySubLimit.objects.filter(policy=policy)
                ],
                "waiting_periods": waiting(policy, today),
                "assets": [
                    {
                        "asset_id": None if a.asset_id is None else str(a.asset_id),
                        "asset_label": a.asset_label,
                    }
                    for a in PolicyAsset.objects.filter(policy=policy)
                ],
                "void_reason": policy.void_reason,
            }
        )
    if vis.can("nominees"):
        out["nominees"] = [
            {
                "id": str(n.id),
                "display_name": n.display_name,
                "relationship": n.relationship,
                "share_percent": str(n.share_percent),
                "identifier_last4": n.identifier_last4,
            }
            for n in PolicyNominee.objects.filter(policy=policy)
        ]
        out["nominee_note"] = None if out["nominees"] else "No nominee recorded"
    if vis.can("documents"):
        out["document_ids"] = [
            str(d.document_id) for d in PolicyDocument.objects.filter(policy=policy)
        ]
    if vis.can("premiums"):
        schedule = PremiumSchedule.objects.filter(policy=policy).first()
        out["premium"] = (
            None
            if schedule is None
            else {
                "amount": money(schedule.amount),
                "frequency": schedule.frequency,
                "first_due_date": schedule.first_due_date,
                "default_payer_person_id": None
                if schedule.default_payer_person_id is None
                else str(schedule.default_payer_person_id),
                "change_reason": schedule.change_reason,
            }
        )
    out["areas"] = sorted(vis.areas)
    return out


def totals(policies: list[Policy], today: dt.date) -> dict[str, Any]:
    active = [p for p in policies if state.is_active(state.policy_status(p, today))]
    result = totals_by_type([CoverItem(str(p.id), p.policy_type, p.sum_assured) for p in active])
    return {
        "by_type": {k: money(v) for k, v in sorted(result.by_type.items())},
        "excluded_unknown": list(result.unknown),
    }
