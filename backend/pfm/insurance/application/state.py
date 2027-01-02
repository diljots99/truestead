"""Derived state of a policy and its dues, read on demand (research R3): never stored."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from django.db.models import Sum

from pfm.insurance.domain import status as status_rules
from pfm.insurance.infrastructure.models import (
    Policy,
    PolicyEvent,
    PremiumDue,
    PremiumPayment,
)


def paid_amount(due: PremiumDue) -> Decimal:
    total = PremiumPayment.objects.filter(due=due, voided_at=None).aggregate(t=Sum("amount"))["t"]
    return total or Decimal(0)


def is_paid(due: PremiumDue) -> bool:
    return bool(paid_amount(due) >= due.amount)


def due_facts(policy: Policy) -> list[status_rules.DueFact]:
    return [
        status_rules.DueFact(d.due_date, d.grace_end_date, is_paid(d), d.skipped_reason is not None)
        for d in PremiumDue.objects.filter(policy=policy).order_by("due_date")
    ]


def event_facts(policy: Policy) -> list[status_rules.EventFact]:
    return [
        status_rules.EventFact(e.kind, e.occurred_on)
        for e in PolicyEvent.objects.filter(policy=policy).order_by("occurred_on", "created_at")
    ]


def renewed(policy: Policy) -> bool:
    return Policy.objects.filter(predecessor=policy, void_reason=None).exists()


def policy_status(policy: Policy, today: dt.date) -> str:
    return status_rules.derive_status(
        today=today,
        term_end=policy.term_end_date,
        events=event_facts(policy),
        dues=due_facts(policy),
        renewed=renewed(policy),
    )


def is_active(status: str) -> bool:
    return status in ("active", "in_grace", "may_have_lapsed")
