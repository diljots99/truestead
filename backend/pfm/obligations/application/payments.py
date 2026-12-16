"""One payment that settled one or more bills (specs/026, prototype "Payments").

A payment is not a record of its own: it is a posted ledger line together with the bill matches on
it, so there is nothing to migrate and nothing to keep in step. Recording one posts a normal
double-entry expense and matches its line to the chosen bills. Reversing one posts a reversal when
it was recorded here; a line that came from somewhere else (a statement) is only unlinked.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.db import transaction

from pfm.accounts.application import obligation_port
from pfm.audit.application.services import AuditActor
from pfm.common.api.paging import paginate
from pfm.common.clock import household_today
from pfm.common.money import Money
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import Actor
from pfm.ledger.application import corrections, entries, transactions
from pfm.ledger.application import obligation_port as ledger
from pfm.ledger.application.posting import PostingContext
from pfm.ledger.application.visibility import can_see
from pfm.obligations.application import (
    feed,
    matching,
    obligations,
    read_model,
    visibility,
)
from pfm.obligations.infrastructure.models import ObligationMatch, Occurrence

RECORDED_HERE = "bill_payment"
METHODS = ("UPI", "Net banking", "Card", "Cash", "Cheque", "Auto-debit")
PAISA = Decimal("0.01")


@dataclass(frozen=True)
class BillAmount:
    occurrence_id: uuid.UUID
    amount: Decimal


@dataclass(frozen=True)
class NewPayment:
    from_account_id: uuid.UUID
    date: dt.date
    method: str
    bills: tuple[BillAmount, ...]
    reference: str = ""
    total: Decimal | None = None


def _money(amount: Decimal) -> dict[str, str] | None:
    return read_model.money_json(amount)


def _payment_json(line: ledger.PaymentLine, matches: list[ObligationMatch]) -> dict[str, Any]:
    active = [m for m in matches if m.state == "active"]
    recorded = line.source_ref.get("recorded_from") == RECORDED_HERE
    # A payment recorded here is money posted to the ledger: it stays a payment until that entry is
    # reversed, even if every bill was later unmatched. A statement line is one only while matched.
    reversed_ = ledger.is_reversed(line.entry_id) if recorded else not active
    shown = matches if reversed_ else active
    occurrences = [m.occurrence for m in shown]
    status = {r["id"]: r for r in read_model.summaries(occurrences, household_today())}
    applied = sum((m.amount for m in active), Decimal(0))
    return {
        "id": str(line.line_id),
        "entry_id": str(line.entry_id),
        "date": line.entry_date.isoformat(),
        "account_label": line.account_name,
        "method": str(line.source_ref["method"]) if recorded else None,
        "reference": str(line.source_ref.get("reference") or "") if recorded else "",
        "description": line.description,
        "total": _money(line.amount),
        "applied": _money(applied),
        "not_applied": _money(line.amount - applied),
        "state": "reversed" if reversed_ else "active",
        "recorded_here": recorded,
        "bills": [
            {
                "match_id": str(m.id),
                "occurrence_id": str(m.occurrence_id),
                "payee_label": m.occurrence.obligation.payee_label,
                "due_date": m.occurrence.due_date.isoformat(),
                "period_start": read_model.iso(m.occurrence.period_start),
                "period_end": read_model.iso(m.occurrence.period_end),
                "bill_amount": status[str(m.occurrence_id)]["amount"],
                "applied": _money(m.amount),
                "status": status[str(m.occurrence_id)]["status"],
            }
            for m in shown
        ],
    }


def _matches_by_line(actor: Actor) -> dict[uuid.UUID, list[ObligationMatch]]:
    """Matches grouped by payment line. A line with a bill the caller cannot see is left out."""
    mine = set(visibility.visible_obligations(actor).values_list("id", flat=True))
    grouped: dict[uuid.UUID, list[ObligationMatch]] = defaultdict(list)
    hidden: set[uuid.UUID] = set()
    rows = ObligationMatch.objects.select_related(
        "occurrence__obligation", "occurrence__terms"
    ).order_by("created_at", "id")
    for m in rows:
        if m.occurrence.obligation_id in mine:
            grouped[m.line_id].append(m)
        else:
            hidden.add(m.line_id)
    return {line: ms for line, ms in grouped.items() if line not in hidden}


def list_payments(actor: Actor, cursor: str | None) -> tuple[list[dict[str, Any]], str | None]:
    grouped = _matches_by_line(actor)
    lines = [
        line for line in ledger.get_lines(list(grouped)) if can_see(actor, line.ledger_account_id)
    ]
    page: list[ledger.PaymentLine]
    page, nxt = paginate(lines, cursor)
    return [_payment_json(line, grouped[line.line_id]) for line in page], nxt


def _find(actor: Actor, line_id: uuid.UUID) -> tuple[ledger.PaymentLine, list[ObligationMatch]]:
    matches = _matches_by_line(actor).get(line_id)
    line = ledger.get_line(line_id)
    if matches is None or line is None or not can_see(actor, line.ledger_account_id):
        raise NotVisible("No such payment.")
    return line, matches


def get_payment(actor: Actor, line_id: uuid.UUID) -> dict[str, Any]:
    return _payment_json(*_find(actor, line_id))


def _payable(actor: Actor, wanted: BillAmount) -> Occurrence:
    occ = obligations.get_occurrence(actor, wanted.occurrence_id)
    feed.refuse_if_owned(occ)
    name = occ.obligation.payee_label
    if occ.state not in ("expected", "received"):
        raise Conflict(f"{name} is no longer due.")
    if read_model.coverage_map([occ.id]):
        raise Conflict(f"{name} is already paid in advance.")
    if occ.amount is None:
        raise Problem(f"Record the amount of {name} first.", code="amount_unknown")
    left = occ.amount - read_model.matched_totals([occ.id]).get(occ.id, Decimal(0))
    if wanted.amount <= 0 or wanted.amount != wanted.amount.quantize(PAISA):
        raise Problem(f"Enter an amount for {name}, in rupees and paise.", code="invalid_amount")
    if wanted.amount > left:
        raise Problem(f"{name} has less than that left to pay.", code="invalid_amount")
    return occ


def _post(
    actor: Actor, audit: AuditActor, data: NewPayment, bills: list[Occurrence], total: Decimal
) -> uuid.UUID:
    description = (
        bills[0].obligation.payee_label if len(bills) == 1 else f"Payment for {len(bills)} bills"
    )
    parts = [
        transactions.SplitPart(
            Money(wanted.amount, "INR"),
            occ.obligation.category_id,
            memo=occ.obligation.payee_label,
        )
        for wanted, occ in zip(data.bills, bills, strict=True)
    ]
    spare = total - sum((w.amount for w in data.bills), Decimal(0))
    if spare:
        parts.append(transactions.SplitPart(Money(spare, "INR"), memo="Not yet applied to a bill"))
    split = len(parts) > 1
    request = transactions.TransactionRequest(
        kind="split" if split else "expense",
        date=data.date,
        description=description,
        amount=Money(total, "INR"),
        from_account_id=data.from_account_id,
        category_id=None if split else parts[0].category_id,
        parts=tuple(parts) if split else (),
        reference=data.reference or None,
    )
    ctx = PostingContext(
        actor=audit,
        source_ref_extra={
            "recorded_from": RECORDED_HERE,
            "method": data.method,
            "reference": data.reference,
        },
    )
    return transactions.record(request, actor, ctx).id


@transaction.atomic
def record_payment(actor: Actor, audit: AuditActor, data: NewPayment) -> dict[str, Any]:
    if len({w.occurrence_id for w in data.bills}) != len(data.bills):
        raise Problem("Each bill can appear only once.", code="duplicate_bill")
    # Lock the bills first, so two payments at once cannot both take what is left.
    list(
        Occurrence.objects.select_for_update()
        .filter(id__in=[w.occurrence_id for w in data.bills])
        .order_by("id")
    )
    bills = [_payable(actor, w) for w in data.bills]
    applied = sum((w.amount for w in data.bills), Decimal(0))
    total = applied if data.total is None else data.total
    if total != total.quantize(PAISA) or total < applied:
        raise Problem("The bills add up to more than you paid.", code="invalid_total")
    with matching.quiet():
        entry_id = _post(actor, audit, data, bills, total)
    line = ledger.outgoing_lines_for_entry(entry_id)[0]
    cash = obligation_port.is_cash_account(line.ledger_account_id)
    for wanted, occ in zip(data.bills, bills, strict=True):
        matching.create_match(
            occ,
            entry_id,
            line.line_id,
            wanted.amount,
            "cash_link" if cash else "manual",
            ["Recorded as a payment"],
            audit,
            str(actor.user_id),
        )
    return get_payment(actor, line.line_id)


@transaction.atomic
def reverse_payment(actor: Actor, audit: AuditActor, line_id: uuid.UUID) -> dict[str, Any]:
    line, matches = _find(actor, line_id)
    active = [m for m in matches if m.state == "active"]
    recorded = line.source_ref.get("recorded_from") == RECORDED_HERE
    if ledger.is_reversed(line.entry_id) if recorded else not active:
        raise Conflict("This payment was already reversed.")
    if recorded:
        corrections.correct(
            entries.get_entry(actor, line.entry_id),
            "Bill payment reversed",
            None,
            actor,
            PostingContext(actor=audit),
        )
    else:
        for m in active:
            matching.void_match(m, "owner", audit, str(actor.user_id))
    return get_payment(actor, line_id)
