# mypy: disable-error-code="no-any-return"
"""Tenant bills: draft from rent, utilities, reimbursements and late fees; issue; void (T151, T152).

A bill is a record, not a ledger entry. Lines are fixed once the bill is issued, the number is
gap-free per household, and a bill is never deleted: it is voided.
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from django.db import transaction
from django.db.models import Max

from pfm.properties.application import rent
from pfm.properties.application.audit import AuditActor, audit
from pfm.properties.application.errors import Conflict, Invalid, NotFound
from pfm.properties.domain import bills as rules
from pfm.properties.domain import late_fee as fee_rules
from pfm.properties.infrastructure import models as m


def get_bill(bill_id: uuid.UUID) -> m.TenantBill:
    try:
        return m.TenantBill.objects.get(id=bill_id)
    except m.TenantBill.DoesNotExist as exc:
        raise NotFound("That bill does not exist.") from exc


def lines_of(bill: m.TenantBill) -> list[m.TenantBillLine]:
    return list(m.TenantBillLine.objects.filter(bill=bill).order_by("created_at", "id"))


@transaction.atomic
def draft_bill(actor: AuditActor, tenancy: m.Tenancy, period: dt.date) -> m.TenantBill:
    """A draft for the month: the month's rent line. More lines are added with `add_line`."""
    if tenancy.status == "closed":
        raise Conflict("This tenancy is closed.")
    period = period.replace(day=1)
    if m.TenantBill.objects.filter(tenancy=tenancy, period=period).exclude(status="void").exists():
        raise Conflict("This month already has a bill.")
    due = m.RentDue.objects.filter(tenancy=tenancy, period=period).first()
    bill = m.TenantBill.objects.create(
        tenancy=tenancy, period=period, currency=tenancy.currency, created_by=str(actor.actor_id)
    )
    if due is not None:
        m.TenantBillLine.objects.create(
            bill=bill, kind="rent", amount=due.amount, description=f"Rent for {period:%b %Y}",
            source_type="rent_due", source_id=due.id, created_by=str(actor.actor_id),
        )  # fmt: skip
    audit(actor, "bill.draft", "tenant_bill", bill.id, None, {"period": str(period)})
    return bill


@transaction.atomic
def add_line(
    actor: AuditActor,
    bill: m.TenantBill,
    kind: str,
    amount: Decimal,
    description: str,
    computation: str = "",
    source_type: str | None = None,
    source_id: uuid.UUID | None = None,
) -> m.TenantBillLine:
    if bill.status != "draft":
        raise Conflict("Lines cannot change once a bill is issued.")
    if kind not in rules.LINE_KINDS:
        raise Invalid("Choose a line kind from the list.")
    line = m.TenantBillLine.objects.create(
        bill=bill, kind=kind, amount=amount, description=description, computation=computation,
        source_type=source_type, source_id=source_id, created_by=str(actor.actor_id),
    )  # fmt: skip
    return line


@transaction.atomic
def add_late_fee_lines(
    actor: AuditActor, bill: m.TenantBill, today: dt.date, rule: fee_rules.LateFeeRule
) -> int:
    """One fee line per overdue rent month, once per month per bill (idempotent, R8)."""
    added = 0
    have = {
        row.source_id
        for row in m.TenantBillLine.objects.filter(bill__tenancy=bill.tenancy, kind="late_fee")
        .exclude(bill__status="void")
    }  # fmt: skip
    for d in rent.dues(bill.tenancy, today):
        if d.status not in ("overdue", "partly_received") or d.id in have:
            continue
        fee = fee_rules.compute_late_fee(
            rule, fee_rules.OverdueItem("rent", d.period, d.due_date, d.outstanding), today
        )
        if fee is None:
            continue
        add_line(
            actor, bill, "late_fee", fee.amount, f"Late fee for {d.period:%b %Y}", fee.computation,
            "rent_due", d.id,
        )  # fmt: skip
        added += 1
    return added


@transaction.atomic
def issue(actor: AuditActor, bill: m.TenantBill, today: dt.date) -> m.TenantBill:
    bill = m.TenantBill.objects.select_for_update().get(id=bill.id)
    if bill.status != "draft":
        raise Conflict("Only a draft can be issued.")
    lines = [rules.Line(r.kind, r.amount, r.description) for r in lines_of(bill)]
    try:
        total = rules.bill_total(lines)
        rules.check_issue(total, lines)
    except rules.BillError as exc:
        raise Invalid(str(exc)) from exc
    last = m.TenantBill.objects.aggregate(n=Max("number"))["n"] or 0
    bill.number = last + 1
    bill.total = total
    bill.status = "issued"
    bill.issued_on = today
    bill.save()
    audit(
        actor,
        "bill.issue",
        "tenant_bill",
        bill.id,
        None,
        {"number": bill.number, "total": str(total)},
    )
    return bill


@transaction.atomic
def void(actor: AuditActor, bill: m.TenantBill, reason: str) -> m.TenantBill:
    if bill.status != "issued":
        raise Conflict("Only an issued bill can be voided.")
    if not reason.strip():
        raise Invalid("Say why the bill is voided.")
    bill.status = "void"
    bill.voided_reason = reason
    bill.save()
    audit(actor, "bill.void", "tenant_bill", bill.id, None, {"reason": reason})
    return bill


@transaction.atomic
def waive_late_fee(actor: AuditActor, line: m.TenantBillLine, reason: str) -> m.TenantBillLine:
    if line.kind != "late_fee":
        raise Invalid("Only a late fee can be waived.")
    if m.TenantBill.objects.get(id=line.bill_id).status != "draft":
        raise Conflict("Lines cannot change once a bill is issued; void the bill and redraft.")
    if not reason.strip():
        raise Invalid("Say why the fee is waived.")
    line.amount = Decimal("0.00")
    line.waived_reason = reason
    line.save()
    audit(actor, "bill.waive_fee", "tenant_bill_line", line.id, None, {"reason": reason})
    return line
