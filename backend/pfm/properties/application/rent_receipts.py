# mypy: disable-error-code="no-any-return"
"""Rent receipts (US9: T167): a PDF of rent actually received in a period, stored in the vault.
Numbers run 1, 2, 3 per household with no gaps; a receipt is never edited or deleted."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import Max

from pfm.properties.application import rent
from pfm.properties.application.audit import AuditActor, audit
from pfm.properties.application.errors import Conflict, Invalid
from pfm.properties.infrastructure import models as m
from pfm.properties.infrastructure.pdf import rent_receipt

ZERO = Decimal("0.00")


def list_for(tenancy: m.Tenancy) -> list[m.RentReceipt]:
    return list(m.RentReceipt.objects.filter(tenancy=tenancy).order_by("number"))


def months_received(
    tenancy: m.Tenancy, start: dt.date, end: dt.date, today: dt.date
) -> list[tuple[dt.date, Decimal]]:
    first = start.replace(day=1)
    return [
        (d.period, d.received)
        for d in rent.dues(tenancy, today)
        if first <= d.period <= end and d.received > 0
    ]


@transaction.atomic
def generate(
    actor: AuditActor,
    tenancy: m.Tenancy,
    start: dt.date,
    end: dt.date,
    today: dt.date,
    include_landlord_pan: bool = False,
) -> m.RentReceipt:
    from pfm.documents.application import services as vault

    if end < start:
        raise Invalid("The period must end on or after it starts.")
    if include_landlord_pan:
        raise Invalid("The landlord's PAN cannot be added to receipts yet.")
    months = months_received(tenancy, start, end, today)
    total = sum((a for _, a in months), ZERO)
    if total <= 0:
        raise Invalid("No rent was received in that period, so there is nothing to receipt.")
    number = (m.RentReceipt.objects.aggregate(n=Max("number"))["n"] or 0) + 1
    unit = tenancy.unit
    pdf = rent_receipt.render(
        rent_receipt.ReceiptModel(
            number=number,
            tenant_name=tenancy.primary_tenant.display_name,
            property_name=unit.property.name,
            unit_name=unit.name,
            period_from=f"{start:%d %b %Y}",
            period_to=f"{end:%d %b %Y}",
            amount=f"{total:.2f}",
            currency=tenancy.currency,
            months=tuple((f"{p:%b %Y}", f"{a:.2f}") for p, a in months),
            issued_on=f"{today:%d %b %Y}",
        )
    )
    stored = vault.store(pdf, f"rent-receipt-{number:05d}.pdf", actor, source="rent_receipt")
    try:
        with transaction.atomic():
            row = m.RentReceipt.objects.create(
                tenancy=tenancy, number=number, period_from=start, period_to=end, amount=total,
                document_id=stored.document.id, created_by=str(actor.actor_id),
            )  # fmt: skip
    except IntegrityError as exc:
        raise Conflict("Another receipt was made at the same time; try again.") from exc
    audit(actor, "receipt.generate", "rent_receipt", row.id, None, {"number": number})
    return row
