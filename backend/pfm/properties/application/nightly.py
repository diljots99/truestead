# mypy: disable-error-code="no-any-return"
"""Nightly work for one household (T029, T057, T081, T186): extend schedules, start tenancies,
release advance rent as months arrive, and expire grants. Idempotent: safe to run twice."""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from decimal import Decimal

from django.db import transaction

from pfm.properties.application import grants, late_fees, ports, rent, tenancies
from pfm.properties.application.audit import SYSTEM, AuditActor
from pfm.properties.domain import allocation
from pfm.properties.infrastructure import models as m

ZERO = Decimal("0.00")


@dataclass(frozen=True)
class NightlyResult:
    rows_added: int
    started: int
    advance_released: Decimal
    grants_expired: int
    late_fee_lines: int = 0


@transaction.atomic
def release_advance(actor: AuditActor, tenancy: m.Tenancy, today: dt.date) -> Decimal:
    """Move advance rent onto months now due, oldest first (`advance_rent_release`)."""
    held = rent.advance_held(tenancy)
    if held <= 0:
        return ZERO
    items = [
        allocation.OpenItem(str(d.id), "rent", d.period, d.due_date, d.outstanding)
        for d in rent.dues(tenancy, today)
        if d.due_date <= today and d.status not in ("waived",)
    ]
    applied = allocation.allocate_payment(held, items).applied
    total = sum((a.amount for a in applied), ZERO)
    if total <= 0:
        return ZERO
    entry = ports.ledger().release_advance_rent(tenancy.id, total, today)
    m.PaymentAllocation.objects.create(
        tenancy=tenancy, entry_id=entry, item_type="advance", amount=-total, matched_by="auto",
        created_by=str(actor.actor_id),
    )  # fmt: skip
    for a in applied:
        m.PaymentAllocation.objects.create(
            tenancy=tenancy, entry_id=entry, item_type="rent_due", item_id=uuid.UUID(a.item_id),
            amount=a.amount, matched_by="auto", created_by=str(actor.actor_id),
        )  # fmt: skip
    return total


def run(today: dt.date, actor: AuditActor = SYSTEM) -> NightlyResult:
    added = started = fees = 0
    released = ZERO
    for t in m.Tenancy.objects.exclude(status="closed"):
        added += tenancies.extend_schedule(t, today)
        if t.status == "upcoming" and t.start_date <= today:
            t.status = "active"
            t.save()
            started += 1
        released += release_advance(actor, t, today)
        if t.status != "upcoming":
            fees += late_fees.apply_nightly(actor, t, today)
    expired = grants.expire_due(actor, today)
    return NightlyResult(added, started, released, expired, fees)
