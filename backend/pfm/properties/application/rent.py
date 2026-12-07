# mypy: disable-error-code="no-any-return"
"""Rent status and arrears, computed on read from schedule rows and allocations (R3, R6)."""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from decimal import Decimal

from django.db import transaction
from django.db.models import Sum

from pfm.properties.application.audit import AuditActor, audit
from pfm.properties.application.errors import Conflict, Invalid, NotFound
from pfm.properties.domain import ageing, allocation
from pfm.properties.infrastructure import models as m

ZERO = Decimal("0.00")


@dataclass(frozen=True)
class DueView:
    id: uuid.UUID
    period: dt.date
    due_date: dt.date
    amount: Decimal
    received: Decimal
    status: str
    basis: str

    @property
    def outstanding(self) -> Decimal:
        return max(self.amount - self.received, ZERO)


def grace_days(tenancy: m.Tenancy) -> int:
    term = m.TenancyTerm.objects.filter(tenancy=tenancy).order_by("-effective_from").first()
    if term and term.rent_grace_days is not None:
        return term.rent_grace_days
    prop = tenancy.unit.property
    return int(prop.settings.get("rent_overdue_grace_days", 5))


def received_by_item(tenancy: m.Tenancy) -> dict[uuid.UUID, Decimal]:
    rows = (
        m.PaymentAllocation.objects.filter(tenancy=tenancy, item_type="rent_due")
        .values("item_id")
        .annotate(total=Sum("amount"))
    )
    return {r["item_id"]: r["total"] for r in rows}


def dues(tenancy: m.Tenancy, today: dt.date) -> list[DueView]:
    received = received_by_item(tenancy)
    grace = grace_days(tenancy)
    waived = set(
        m.RentAdjustment.objects.filter(rent_due__tenancy=tenancy, kind="waive").values_list(
            "rent_due_id", flat=True
        )
    )
    out: list[DueView] = []
    for row in m.RentDue.objects.filter(tenancy=tenancy).order_by("period"):
        got = received.get(row.id, ZERO)
        status = allocation.rent_status(
            row.amount, got, row.due_date, today, grace, row.id in waived
        )
        out.append(DueView(row.id, row.period, row.due_date, row.amount, got, status, row.basis))
    return out


def advance_held(tenancy: m.Tenancy) -> Decimal:
    total = m.PaymentAllocation.objects.filter(tenancy=tenancy, item_type="advance").aggregate(
        t=Sum("amount")
    )["t"]
    return total or ZERO


def arrears(tenancy: m.Tenancy, today: dt.date) -> dict[str, Decimal]:
    """Overdue rent by age bucket; waived and not-yet-due rows never count."""
    items = [
        ageing.Overdue(d.due_date, d.outstanding)
        for d in dues(tenancy, today)
        if d.status in ("overdue", "partly_received")
    ]
    return ageing.age_arrears(items, today)


def arrears_total(tenancy: m.Tenancy, today: dt.date) -> Decimal:
    return sum(arrears(tenancy, today).values(), ZERO)


@transaction.atomic
def adjust_rent(
    actor: AuditActor, due_id: uuid.UUID, kind: str, new_amount: Decimal, reason: str
) -> m.RentAdjustment:
    """Waive or reduce one month with a reason; the original row is kept (R3)."""
    try:
        row = m.RentDue.objects.select_for_update().get(id=due_id)
    except m.RentDue.DoesNotExist as exc:
        raise NotFound("That rent month does not exist.") from exc
    if kind not in ("waive", "reduce"):
        raise Invalid("Choose waive or reduce.")
    if not reason.strip():
        raise Invalid("Say why the rent is changed.")
    if kind == "waive":
        new_amount = ZERO
    if new_amount < 0 or new_amount > row.amount:
        raise Invalid("A reduced rent must be between zero and the contract rent.")
    if m.RentAdjustment.objects.filter(rent_due=row).exists():
        raise Conflict("This month has already been adjusted.")
    adj = m.RentAdjustment.objects.create(
        rent_due=row,
        kind=kind,
        new_amount=new_amount,
        reason=reason,
        created_by=str(actor.actor_id),
    )
    if kind == "reduce":
        row.amount = new_amount
        row.basis = "adjusted"
        row.adjustment_reason = reason
        row.save()
    else:
        row.basis = "adjusted"
        row.adjustment_reason = reason
        row.save()
    audit(actor, "rent.adjust", "rent_due", row.id, None, {"kind": kind, "amount": str(new_amount)})
    return adj
