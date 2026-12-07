# mypy: disable-error-code="no-any-return"
"""Match a posted credit to rent, oldest first (R4). Atomic: if any step fails nothing is left.

Rent is received only when a posted credit is matched, so "received" is true by construction.
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from django.db import transaction
from django.db.models import Sum

from pfm.properties.application import ports, rent
from pfm.properties.application.audit import AuditActor, audit
from pfm.properties.application.errors import Conflict, Invalid, NotFound
from pfm.properties.domain import allocation
from pfm.properties.infrastructure import models as m

ZERO = Decimal("0.00")


def already_allocated(entry_id: uuid.UUID) -> Decimal:
    total = m.PaymentAllocation.objects.filter(entry_id=entry_id).aggregate(t=Sum("amount"))["t"]
    return total or ZERO


def candidates(account_id: uuid.UUID, on: dt.date) -> list[m.Tenancy]:
    """Live tenancies whose collection account received the credit."""
    return list(
        m.Tenancy.objects.filter(collection_account_id=account_id, start_date__lte=on).exclude(
            status="closed"
        )
    )


@transaction.atomic
def match_credit(
    actor: AuditActor,
    tenancy_id: uuid.UUID,
    entry_id: uuid.UUID,
    matched_by: str,
    today: dt.date,
    payer_name: str | None = None,
) -> list[m.PaymentAllocation]:
    try:
        tenancy = m.Tenancy.objects.select_related("unit__property").get(id=tenancy_id)
    except m.Tenancy.DoesNotExist as exc:
        raise NotFound("That tenancy does not exist.") from exc
    credit = ports.ledger().get_credit(entry_id)
    if credit is None:
        raise Invalid("That entry is not a posted credit.")
    if already_allocated(entry_id) > 0:
        raise Conflict("This credit is already matched to rent.")
    open_items = [
        allocation.OpenItem(str(d.id), "rent", d.period, d.due_date, d.outstanding)
        for d in rent.dues(tenancy, today)
        if d.status != "waived"
    ]
    result = allocation.allocate_payment(credit.amount, open_items)
    rows: list[m.PaymentAllocation] = []
    parts: list[tuple[str, Decimal]] = []
    for a in result.applied:
        rows.append(
            _row(
                actor,
                tenancy,
                credit,
                "rent_due",
                uuid.UUID(a.item_id),
                a.amount,
                matched_by,
                payer_name,
            )
        )
        parts.append(("rent_receipt", a.amount))
    if result.advance > 0:
        rows.append(
            _row(actor, tenancy, credit, "advance", None, result.advance, matched_by, payer_name)
        )
        parts.append(("advance_rent_received", result.advance))
    m.PaymentAllocation.objects.bulk_create(rows)
    unit = tenancy.unit
    ports.ledger().reclassify_credit(
        entry_id, "rent_receipt", unit.property_id, unit.id, tenancy.id, parts
    )
    audit(
        actor,
        "rent.match",
        "payment_allocation",
        entry_id,
        None,
        {"tenancy_id": str(tenancy.id), "amount": str(credit.amount)},
    )
    return rows


def _row(
    actor: AuditActor,
    tenancy: m.Tenancy,
    credit: ports.CreditRef,
    item_type: str,
    item_id: uuid.UUID | None,
    amount: Decimal,
    matched_by: str,
    payer: str | None,
) -> m.PaymentAllocation:
    return m.PaymentAllocation(
        tenant_id=tenancy.tenant_id,
        tenancy=tenancy,
        entry_id=credit.entry_id,
        line_id=credit.line_id,
        item_type=item_type,
        item_id=item_id,
        amount=amount,
        payer_name=payer,
        matched_by=matched_by,
        created_by=str(actor.actor_id),
    )


def try_auto_match(
    actor: AuditActor, entry_id: uuid.UUID, today: dt.date
) -> list[m.PaymentAllocation] | None:
    """Auto-match only for a sole candidate tenancy and an amount equal to a due (OQ-7)."""
    credit = ports.ledger().get_credit(entry_id)
    if credit is None or already_allocated(entry_id) > 0:
        return None
    found = candidates(credit.account_id, credit.on)
    if len(found) != 1:
        return None
    tenancy = found[0]
    amounts = {
        d.outstanding
        for d in rent.dues(tenancy, today)
        if d.status in ("overdue", "expected", "partly_received")
    }
    if credit.amount not in amounts:
        return None
    return match_credit(actor, tenancy.id, entry_id, "auto", today)


@transaction.atomic
def reverse_match(actor: AuditActor, entry_id: uuid.UUID) -> int:
    """Insert mirror rows (append-only) and undo the reclassification."""
    live = list(
        m.PaymentAllocation.objects.filter(
            entry_id=entry_id, status="active", reverses_id__isnull=True
        )
    )
    reversed_ids = set(
        m.PaymentAllocation.objects.filter(
            entry_id=entry_id, reverses_id__isnull=False
        ).values_list("reverses_id", flat=True)
    )
    todo = [r for r in live if r.id not in reversed_ids]
    if not todo:
        raise Conflict("This credit has no active match to reverse.")
    mirrors = [
        m.PaymentAllocation(
            tenant_id=r.tenant_id,
            tenancy=r.tenancy,
            entry_id=r.entry_id,
            line_id=r.line_id,
            item_type=r.item_type,
            item_id=r.item_id,
            amount=-r.amount,
            matched_by=r.matched_by,
            status="reversed",
            reverses_id=r.id,
            created_by=str(actor.actor_id),
        )
        for r in todo
    ]
    m.PaymentAllocation.objects.bulk_create(mirrors)
    ports.ledger().reverse_reclassification(entry_id)
    audit(actor, "rent.unmatch", "payment_allocation", entry_id, None, {"rows": len(todo)})
    return len(todo)
