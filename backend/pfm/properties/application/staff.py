# mypy: disable-error-code="no-any-return"
"""Staff, advances and vendors (US7: T131 to T133). No messaging to staff or vendors exists."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from django.db import transaction
from django.db.models import Sum

from pfm.properties.application.audit import AuditActor, audit
from pfm.properties.application.errors import Invalid, NotFound
from pfm.properties.domain import shares as share_rules
from pfm.properties.infrastructure import crypto
from pfm.properties.infrastructure import models as m

ZERO = Decimal("0.00")


@transaction.atomic
def add_vendor(
    actor: AuditActor,
    tenant_id: uuid.UUID,
    name: str,
    services: list[str],
    contact: str | None = None,
) -> m.Vendor:
    if not name.strip():
        raise Invalid("Give the vendor a name.")
    v = m.Vendor(name=name, services=services, created_by=str(actor.actor_id))
    if contact:
        sealed = crypto.seal(tenant_id, contact)
        v.contact_ciphertext, v.contact_last4 = sealed.ciphertext, sealed.last4
    v.save()
    audit(actor, "vendor.add", "vendor", v.id, None, {"name": name})
    return v


@transaction.atomic
def add_staff(
    actor: AuditActor,
    tenant_id: uuid.UUID,
    name: str,
    role: str,
    pay_amount: Decimal,
    pay_frequency: str = "monthly",
    pay_day: int | None = None,
    contact: str | None = None,
    id_number: str | None = None,
) -> m.StaffMember:
    if not name.strip() or pay_amount < 0 or pay_frequency not in ("monthly", "per_visit"):
        raise Invalid("Give a name, a pay amount and monthly or per-visit pay.")
    if pay_day is not None and not 1 <= pay_day <= 28:
        raise Invalid("The pay day must be between 1 and 28.")
    s = m.StaffMember(
        name=name, role=role, pay_amount=pay_amount, pay_frequency=pay_frequency, pay_day=pay_day,
        created_by=str(actor.actor_id),
    )  # fmt: skip
    if contact:
        c = crypto.seal(tenant_id, contact)
        s.contact_ciphertext, s.contact_last4 = c.ciphertext, c.last4
    if id_number:
        i = crypto.seal(tenant_id, id_number)
        s.id_ciphertext, s.id_last4 = i.ciphertext, i.last4
    s.save()
    audit(actor, "staff.add", "staff_member", s.id, None, {"role": role})
    return s


@transaction.atomic
def assign(
    actor: AuditActor,
    staff: m.StaffMember,
    assignments: list[tuple[m.ManagedProperty, Decimal]],
    effective_from: dt.date,
) -> None:
    """Cost shares across properties must add up to exactly 100 (T127)."""
    total = sum((p for _, p in assignments), Decimal(0))
    if not assignments or total != Decimal(100) or any(p <= 0 for _, p in assignments):
        raise Invalid("Shares across properties must add up to exactly 100.")
    for prop, pct in assignments:
        m.StaffAssignment.objects.create(
            staff=staff, property=prop, share_percent=pct, effective_from=effective_from,
            created_by=str(actor.actor_id),
        )  # fmt: skip


def split_payment(staff: m.StaffMember, amount: Decimal, on: dt.date) -> dict[uuid.UUID, Decimal]:
    """Split a payment by the assignment set in force; parts sum to the payment."""
    rows = list(m.StaffAssignment.objects.filter(staff=staff, effective_from__lte=on))
    if not rows:
        raise Invalid("Assign this staff member to a property first.")
    latest = max(r.effective_from for r in rows)
    current = [r for r in rows if r.effective_from == latest]
    from pfm.common.money import Money

    parts = share_rules.split(
        Money(amount, "INR"), [share_rules.Share(r.property_id, r.share_percent) for r in current]
    )
    return {k: v.amount for k, v in parts.items()}


@transaction.atomic
def give_advance(
    actor: AuditActor, staff: m.StaffMember, amount: Decimal, on: dt.date, months: int = 1
) -> m.StaffAdvance:
    if amount <= 0 or months < 1:
        raise Invalid("An advance needs an amount above zero and at least one month to recover.")
    adv = m.StaffAdvance.objects.create(
        staff=staff, amount=amount, paid_on=on, recovery_plan={"months": months},
        created_by=str(actor.actor_id),
    )  # fmt: skip
    audit(actor, "staff.advance", "staff_advance", adv.id, None, {"amount": str(amount)})
    return adv


def owed(adv: m.StaffAdvance) -> Decimal:
    rec = m.StaffAdvanceRecovery.objects.filter(advance=adv).aggregate(t=Sum("amount"))["t"] or ZERO
    return adv.amount - rec


@transaction.atomic
def recover(
    actor: AuditActor, adv: m.StaffAdvance, amount: Decimal, on: dt.date
) -> m.StaffAdvanceRecovery:
    if amount <= 0 or amount > owed(adv):
        raise Invalid("A recovery must be above zero and no more than what is still owed.")
    rec = m.StaffAdvanceRecovery.objects.create(
        advance=adv, amount=amount, recovered_on=on, created_by=str(actor.actor_id)
    )
    audit(actor, "staff.recover", "staff_advance_recovery", rec.id, None, {"amount": str(amount)})
    return rec


def end_staff(actor: AuditActor, staff: m.StaffMember) -> m.StaffMember:
    if staff.status == "ended":
        raise NotFound("This staff member has already ended.")
    staff.status = "ended"
    staff.save()
    audit(actor, "staff.end", "staff_member", staff.id)
    return staff
