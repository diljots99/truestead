"""The premium facts F14 needs (US7, research R18). Hints only; the tax planner decides."""

from __future__ import annotations

import datetime as dt
import json
import uuid
from decimal import Decimal
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.identity.application.membership import Actor
from pfm.insurance.application import access, errors, seed
from pfm.insurance.application.ports import get_ports
from pfm.insurance.domain import tax_feed as rules
from pfm.insurance.infrastructure.models import (
    Policy,
    PolicyInsured,
    PremiumPayment,
    PremiumSchedule,
    PreventiveCheckup,
)


def _hints() -> dict[str, Any]:
    with (seed.REFERENCE / "premium_tax_classes_v1.json").open(encoding="utf-8") as handle:
        return json.load(handle)  # type: ignore[no-any-return]


def _annual(schedule: PremiumSchedule | None) -> Decimal:
    per_year = {"single": 1, "monthly": 12, "quarterly": 4, "half_yearly": 2, "yearly": 1}
    return Decimal(0) if schedule is None else schedule.amount * per_year[schedule.frequency]


def premiums_for_tax(
    actor: Actor, financial_year: int, person_id: uuid.UUID | None = None
) -> dict[str, Any]:
    """Matched premium payments in the year, with insured people, payer and a section hint."""
    start, end = rules.financial_year_bounds(financial_year)
    hints = _hints()
    ports = get_ports()
    names = {p.id: p for p in ports.people.list_people()}
    visible = {p.id for p in access.visible_policies(actor)}
    rows = []
    payments = PremiumPayment.objects.filter(voided_at=None).select_related("due__policy")
    for pay in payments:
        policy = pay.due.policy
        entry = ports.ledger.get_entry(pay.entry_id)
        if policy.id not in visible or entry is None or not start <= entry.entry_date <= end:
            continue
        insured = list(PolicyInsured.objects.filter(policy=policy))
        if (
            person_id
            and person_id not in {i.person_id for i in insured}
            and person_id != pay.payer_person_id
        ):
            continue
        people = []
        for i in insured:
            born = ports.people.birth_date(i.person_id)
            age = rules.age_on(born, start)
            relation = (
                names[i.person_id].relationship if i.person_id in names else None
            ) or i.relationship_to_proposer
            people.append(
                {
                    "person_id": str(i.person_id),
                    "relationship": relation,
                    "age_on_fy_start": age,
                    "section_hint": rules.section_hint(
                        policy.policy_type,
                        hints["by_policy_type"],
                        relation,
                        age,
                        hints["senior_age"],
                    ),
                }
            )
        row = {
            "payment_id": str(pay.id),
            "policy_id": str(policy.id),
            "policy_type": policy.policy_type,
            "insurer_name": policy.insurer_name,
            "payer_person_id": str(pay.payer_person_id),
            "amount": f"{pay.amount:.2f}",
            "paid_on": entry.entry_date,
            "insured": people,
            "section_hint": people[0]["section_hint"]
            if people
            else hints["by_policy_type"].get(policy.policy_type),
        }
        if policy.treatment == "savings":
            ratio = rules.premium_ratio(
                _annual(PremiumSchedule.objects.filter(policy=policy).first()), policy.sum_assured
            )
            row["premium_to_sum_assured_ratio"] = None if ratio is None else str(ratio)
        rows.append(row)
    checkups = (
        [
            {
                "id": str(c.id),
                "person_id": str(c.person_id),
                "date": c.checkup_date,
                "amount": f"{c.amount:.2f}",
                "payer_person_id": str(c.payer_person_id),
                "section_hint": "80D_preventive",
            }
            for c in PreventiveCheckup.objects.filter(checkup_date__range=(start, end)).order_by(
                "checkup_date"
            )
            if not person_id or c.person_id == person_id
        ]
        if actor.is_owner
        else []
    )
    total = sum((Decimal(r["amount"]) for r in rows), Decimal(0))
    return {
        "financial_year": financial_year,
        "premiums": rows,
        "checkups": checkups,
        "total": f"{total:.2f}",
    }


@transaction.atomic
def add_checkup(actor: Actor, audit: AuditActor, data: dict[str, Any]) -> PreventiveCheckup:
    access.require_owner(actor)
    ports = get_ports()
    if (
        ports.people.get_person(data["person_id"]) is None
        or ports.people.get_person(data["payer_person_id"]) is None
    ):
        raise errors.Invalid("Choose people from this household.")
    if data.get("entry_id") is not None:
        entry = ports.ledger.get_entry(data["entry_id"])
        if entry is None or not entry.posted:
            raise errors.Invalid("Choose a posted payment from your records.")
    policy = Policy.objects.filter(id=data["policy_id"]).first() if data.get("policy_id") else None
    row = PreventiveCheckup.objects.create(
        person_id=data["person_id"],
        policy=policy,
        checkup_date=data["checkup_date"],
        amount=data["amount"],
        payer_person_id=data["payer_person_id"],
        entry_id=data.get("entry_id"),
        created_by=audit.actor_id,
    )
    record_audit(
        audit, "add_checkup", "insurance_checkup", row.id, after={"amount": str(row.amount)}
    )
    return row  # type: ignore[no-any-return]


def list_checkups(actor: Actor, financial_year: int | None) -> list[dict[str, Any]]:
    access.require_owner(actor)
    qs = PreventiveCheckup.objects.order_by("-checkup_date")
    if financial_year is not None:
        start, end = rules.financial_year_bounds(financial_year)
        qs = qs.filter(checkup_date__range=(start, end))
    return [
        {
            "id": str(c.id),
            "person_id": str(c.person_id),
            "date": c.checkup_date,
            "amount": f"{c.amount:.2f}",
            "payer_person_id": str(c.payer_person_id),
        }
        for c in qs
    ]


__all__ = ["dt"]
