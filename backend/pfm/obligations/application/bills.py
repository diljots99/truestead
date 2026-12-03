"""Bills: record the details a bill carries for one occurrence (FR-004, FR-004a, FR-004b).

A bill belongs to one occurrence only: recording it changes that occurrence and no other. When
the components do not add up to the amount due the bill waits in review and no amount is guessed
(Principle II). The consumer number is stored encrypted with a blind index and shown masked.
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor
from pfm.common import fieldcrypt
from pfm.common.problems import Problem
from pfm.documents.application import links
from pfm.identity.application.membership import Actor
from pfm.obligations.application import audit_events as ae
from pfm.obligations.application import generation, read_model, reminders
from pfm.obligations.domain import bill as rules
from pfm.obligations.infrastructure.models import Bill, BillComponent, Occurrence

DOC_TARGET = "obligation_occurrence"


class BillTotalMismatch(Problem):
    code = "bill_total_mismatch"
    title = "The bill's parts do not add up"


@dataclass
class BillData:
    amount_due: Decimal
    due_date: dt.date | None = None
    document_id: uuid.UUID | None = None
    bill_number: str | None = None
    consumer_number: str | None = None
    period_start: dt.date | None = None
    period_end: dt.date | None = None
    units_used: Decimal | None = None
    reading_previous: Decimal | None = None
    reading_current: Decimal | None = None
    previous_balance: Decimal | None = None
    current_charges: Decimal | None = None
    taxes: Decimal | None = None
    rebates: Decimal | None = None
    late_fees: Decimal | None = None
    amount_after_due: Decimal | None = None
    extras: dict[str, str] = field(default_factory=dict)
    components: list[tuple[str, Decimal, str]] = field(default_factory=list)
    reader_id: str | None = None
    reader_version: str | None = None


@transaction.atomic
def record(
    actor: Actor | None,
    audit: AuditActor,
    occ: Occurrence,
    data: BillData,
    origin: str = "manual",
    strict: bool = True,
) -> Bill:
    if data.amount_due < 0:
        raise Problem("The amount due cannot be negative.", code="invalid_amount")
    total = rules.components_total(
        data.previous_balance, data.current_charges, data.taxes, data.rebates, data.late_fees
    )
    status = rules.bill_status(data.amount_due, total, trusted=origin == "email_reader")
    if status == "needs_review" and strict:
        raise BillTotalMismatch(
            f"The parts add up to {total}, but the amount due is {data.amount_due}. Check them."
        )
    due = data.due_date or occ.due_date
    consumer = data.consumer_number
    fields: dict[str, Any] = {
        "document_id": data.document_id,
        "reader_id": data.reader_id,
        "reader_version": data.reader_version,
        "origin": origin,
        "bill_number": data.bill_number,
        "consumer_number_enc": fieldcrypt.seal("consumer", consumer) if consumer else None,
        "consumer_number_index": fieldcrypt.blind_index("consumer", consumer) if consumer else None,
        "period_start": data.period_start,
        "period_end": data.period_end,
        "units_used": data.units_used,
        "reading_previous": data.reading_previous,
        "reading_current": data.reading_current,
        "previous_balance": data.previous_balance,
        "current_charges": data.current_charges,
        "taxes": data.taxes,
        "rebates": data.rebates,
        "late_fees": data.late_fees,
        "amount_due": data.amount_due,
        "due_date": due,
        "amount_after_due": data.amount_after_due,
        "extras": data.extras,
        "status": status,
    }
    bill, _ = Bill.objects.update_or_create(occurrence=occ, defaults=fields)
    bill.components.all().delete()
    for position, (label, amount, kind) in enumerate(data.components):
        BillComponent.objects.create(
            bill=bill, label=label, amount=amount, kind=kind, position=position
        )
    if status != "needs_review":
        occ.amount, occ.amount_basis, occ.amount_after_due = (
            data.amount_due,
            "received",
            data.amount_after_due,
        )
        if occ.state == "expected":
            occ.state = "received"
        if (data.period_start, data.period_end) != (None, None):
            occ.period_start, occ.period_end = data.period_start, data.period_end
        if (
            due != occ.due_date
            and not Occurrence.objects.filter(obligation=occ.obligation, due_date=due).exists()
        ):
            occ.due_date = due  # the bill's own due date is authoritative
        occ.save()
        generation.log(occ, "amount_received", {"bill": str(bill.id), "origin": origin})
    if data.document_id is not None:
        links.link(audit, data.document_id, DOC_TARGET, occ.id, actor=actor)
    ae.audit(
        ae.BILL_RECORDED, "occurrence", occ.id, None, {"status": status, "origin": origin}, audit
    )
    if status != "needs_review":
        reminders.schedule_occurrence(occ)
        from pfm.obligations.application import matching

        matching.try_match_occurrence(occ)
    return bill  # type: ignore[no-any-return]


def masked_consumer(bill: Bill) -> str | None:
    if not bill.consumer_number_enc:
        return None
    return rules.mask_number(fieldcrypt.unseal("consumer", bytes(bill.consumer_number_enc)))


def bill_json(bill: Bill, currency: str = "INR") -> dict[str, Any]:
    def m(value: Decimal | None) -> dict[str, str] | None:
        return read_model.money_json(value, currency)

    return {
        "document_id": str(bill.document_id) if bill.document_id else None,
        "bill_number": bill.bill_number,
        "consumer_number_masked": masked_consumer(bill),
        "period_start": read_model.iso(bill.period_start),
        "period_end": read_model.iso(bill.period_end),
        "units_used": str(bill.units_used) if bill.units_used is not None else None,
        "reading_previous": str(bill.reading_previous)
        if bill.reading_previous is not None
        else None,
        "reading_current": str(bill.reading_current) if bill.reading_current is not None else None,
        "previous_balance": m(bill.previous_balance),
        "current_charges": m(bill.current_charges),
        "taxes": m(bill.taxes),
        "rebates": m(bill.rebates),
        "late_fees": m(bill.late_fees),
        "amount_due": m(bill.amount_due),
        "due_date": read_model.iso(bill.due_date),
        "amount_after_due": m(bill.amount_after_due),
        "extras": bill.extras,
        "components": [
            {"label": c.label, "amount": m(c.amount), "kind": c.kind}
            for c in bill.components.order_by("position")
        ],
        "origin": bill.origin,
        "reader": bill.reader_id,
        "status": bill.status,
    }
