"""Payment application and bill status (R5). Nothing here is stored: it is computed on read.

Payments apply to the oldest open bill first. A payment dated on or before a statement date is
already inside that statement's `payments_credits`, so it is not applied to that bill again.
Unconfirmed payments are never applied.
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass, field
from decimal import Decimal

ZERO = Decimal(0)


@dataclass(frozen=True)
class Bill:
    id: uuid.UUID
    statement_date: dt.date
    due_date: dt.date
    total_due: Decimal
    minimum_due: Decimal


@dataclass(frozen=True)
class Payment:
    id: uuid.UUID
    date: dt.date
    amount: Decimal
    confirmed: bool = True


@dataclass(frozen=True)
class Application:
    payment_id: uuid.UUID
    bill_id: uuid.UUID
    payment_date: dt.date
    amount: Decimal


@dataclass(frozen=True)
class BillResult:
    bill_id: uuid.UUID
    applied: Decimal
    remaining: Decimal
    status: str
    on_time: bool | None
    unconfirmed: Decimal
    interest_warning: bool
    flags: tuple[str, ...] = field(default_factory=tuple)


def due_of(bill: Bill) -> Decimal:
    return max(bill.total_due, ZERO)


def apply_payments(
    bills: list[Bill], payments: list[Payment]
) -> tuple[list[Application], dict[uuid.UUID, Decimal]]:
    """Returns the applications and, per payment id, the amount that applied to no bill."""
    ordered_bills = sorted(bills, key=lambda b: (b.statement_date, str(b.id)))
    open_amount = {b.id: due_of(b) for b in ordered_bills}
    applications: list[Application] = []
    unapplied: dict[uuid.UUID, Decimal] = {}
    for payment in sorted((p for p in payments if p.confirmed), key=lambda p: (p.date, str(p.id))):
        left = payment.amount
        for bill in ordered_bills:
            if left <= ZERO:
                break
            if payment.date <= bill.statement_date or open_amount[bill.id] <= ZERO:
                continue
            part = min(left, open_amount[bill.id])
            applications.append(Application(payment.id, bill.id, payment.date, part))
            open_amount[bill.id] -= part
            left -= part
        unapplied[payment.id] = left
    return applications, unapplied


def status_of(bill: Bill, applied: Decimal, today: dt.date) -> str:
    """nothing_due > paid_in_full > overdue > minimum_paid > partly_paid > due."""
    if bill.total_due <= ZERO:
        return "nothing_due"
    if applied >= bill.total_due:
        return "paid_in_full"
    if today > bill.due_date:
        return "overdue" if applied <= ZERO or applied < bill.minimum_due else "minimum_paid"
    return "partly_paid" if applied > ZERO else "due"


def evaluate(
    bills: list[Bill], payments: list[Payment], today: dt.date
) -> tuple[list[BillResult], list[Application], dict[uuid.UUID, Decimal]]:
    applications, unapplied = apply_payments(bills, payments)
    unconfirmed = sum((p.amount for p in payments if not p.confirmed), ZERO)
    results: list[BillResult] = []
    for bill in bills:
        mine = sorted(
            (a for a in applications if a.bill_id == bill.id), key=lambda a: a.payment_date
        )
        applied = sum((a.amount for a in mine), ZERO)
        status = status_of(bill, applied, today)
        on_time: bool | None = None
        if status == "paid_in_full" and bill.total_due > ZERO:
            on_time = _completed_on(mine, bill.total_due) <= bill.due_date
        results.append(
            BillResult(
                bill_id=bill.id,
                applied=applied,
                remaining=max(due_of(bill) - applied, ZERO),
                status=status,
                on_time=on_time,
                unconfirmed=unconfirmed if unconfirmed > ZERO else ZERO,
                interest_warning=interest_warning(bill, applied, today),
                flags=("payment_not_confirmed",) if unconfirmed > ZERO else (),
            )
        )
    return results, applications, unapplied


def _completed_on(applications: list[Application], total: Decimal) -> dt.date:
    """The date of the payment that brought the applied amount up to the total."""
    running = ZERO
    for a in applications:
        running += a.amount
        if running >= total:
            return a.payment_date
    raise AssertionError("a paid bill has a completing payment")  # pragma: no cover


def interest_warning(bill: Bill, applied: Decimal, today: dt.date) -> bool:
    """Interest will be charged when the due date has come and the whole bill is not paid."""
    return bill.total_due > ZERO and today >= bill.due_date and applied < bill.total_due
