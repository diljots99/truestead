# mypy: disable-error-code="no-any-return"
"""Maintenance tickets, quotes, invoices and cost bearer (US6: T122 to T124)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from django.db import transaction

from pfm.properties.application import bills
from pfm.properties.application.audit import AuditActor, audit
from pfm.properties.application.errors import Conflict, Invalid, NotFound
from pfm.properties.infrastructure import models as m

TRANSITIONS = {
    "open": {"approved", "cancelled"},
    "approved": {"in_progress", "cancelled"},
    "in_progress": {"done", "cancelled"},
    "done": set(),
    "cancelled": set(),
}
PRIORITIES = {"low", "normal", "high", "urgent"}


def get_ticket(ticket_id: uuid.UUID) -> m.Ticket:
    try:
        return m.Ticket.objects.get(id=ticket_id)
    except m.Ticket.DoesNotExist as exc:
        raise NotFound("That ticket does not exist.") from exc


@transaction.atomic
def open_ticket(
    actor: AuditActor,
    prop: m.ManagedProperty,
    issue: str,
    reported_on: dt.date,
    priority: str = "normal",
    unit_id: uuid.UUID | None = None,
    cost_bearer: str = "owner",
) -> m.Ticket:
    if not issue.strip():
        raise Invalid("Describe the issue.")
    if priority not in PRIORITIES or cost_bearer not in ("owner", "tenant"):
        raise Invalid("Choose a priority and who bears the cost from the lists.")
    t = m.Ticket.objects.create(
        property=prop, issue=issue, reported_on=reported_on, priority=priority, unit_id=unit_id,
        cost_bearer=cost_bearer, history=[{"status": "open", "on": str(reported_on)}],
        created_by=str(actor.actor_id),
    )  # fmt: skip
    audit(actor, "ticket.open", "ticket", t.id, None, {"issue": issue[:80]})
    return t


@transaction.atomic
def transition(
    actor: AuditActor, ticket: m.Ticket, to: str, on: dt.date, note: str | None = None
) -> m.Ticket:
    if to not in TRANSITIONS.get(ticket.status, set()):
        raise Conflict(
            f"A {ticket.status.replace('_', ' ')} ticket cannot become {to.replace('_', ' ')}."
        )
    if to == "done":
        has_invoice = m.TicketInvoice.objects.filter(ticket=ticket).exists()
        if not has_invoice and not (note and note.strip()):
            raise Invalid("Add the invoice, or a note saying why there is none.")
        ticket.done_note = note
    audit(
        actor, "ticket.transition", "ticket", ticket.id, {"status": ticket.status}, {"status": to}
    )
    ticket.status = to
    ticket.history = [*ticket.history, {"status": to, "on": str(on)}]
    ticket.save()
    return ticket


@transaction.atomic
def add_quote(
    actor: AuditActor, ticket: m.Ticket, vendor: m.Vendor, amount: Decimal
) -> m.TicketQuote:
    if amount <= 0:
        raise Invalid("A quote must be above zero.")
    return m.TicketQuote.objects.create(
        ticket=ticket, vendor=vendor, amount=amount, created_by=str(actor.actor_id)
    )


@transaction.atomic
def approve_quote(
    actor: AuditActor, ticket: m.Ticket, quote: m.TicketQuote, approver: uuid.UUID, on: dt.date
) -> m.Ticket:
    if quote.ticket_id != ticket.id:
        raise NotFound("That quote is for another ticket.")
    m.TicketQuote.objects.filter(id=quote.id).update(approved=True, approved_by=approver)
    ticket.vendor = quote.vendor
    ticket.save()
    return transition(actor, ticket, "approved", on)


@transaction.atomic
def add_invoice(
    actor: AuditActor,
    ticket: m.Ticket,
    amount: Decimal,
    payment_amount: Decimal | None = None,
    payment_entry_id: uuid.UUID | None = None,
) -> m.TicketInvoice:
    """Invoice versus payment: the difference is shown, never hidden."""
    if amount <= 0:
        raise Invalid("An invoice must be above zero.")
    diff = None if payment_amount is None else amount - payment_amount
    inv = m.TicketInvoice.objects.create(
        ticket=ticket, amount=amount, payment_entry_id=payment_entry_id, matched_difference=diff,
        created_by=str(actor.actor_id),
    )  # fmt: skip
    audit(actor, "ticket.invoice", "ticket_invoice", inv.id, None, {"amount": str(amount)})
    return inv


def tenant_cost(ticket: m.Ticket) -> Decimal:
    """What the tenant owes for this ticket: the invoices when the tenant bears the cost."""
    if ticket.cost_bearer != "tenant":
        return Decimal("0.00")
    return sum((i.amount for i in m.TicketInvoice.objects.filter(ticket=ticket)), Decimal("0.00"))


@transaction.atomic
def bill_reimbursement(actor: AuditActor, ticket: m.Ticket, bill: m.TenantBill) -> m.TenantBillLine:
    amount = tenant_cost(ticket)
    if amount <= 0:
        raise Invalid("There is no tenant-borne cost on this ticket.")
    if (
        m.TenantBillLine.objects.filter(source_type="ticket", source_id=ticket.id)
        .exclude(bill__status="void")
        .exists()
    ):
        raise Conflict("This ticket is already on a bill.")
    return bills.add_line(
        actor, bill, "reimbursement", amount, f"Repair: {ticket.issue[:60]}", "Invoice total",
        "ticket", ticket.id,
    )  # fmt: skip
