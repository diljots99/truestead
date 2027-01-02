"""Receive a bill from a deterministic reader (FR-004a, research R6).

Ingestion (004) emits a typed `BillRead`. It is routed by the keyed blind index of the consumer
number, then by the watched sender. If no obligation or no single occurrence fits, nothing is
recorded and the bill waits for the owner (the ingestion review queue holds the document). F08
only consumes the typed result; the reader and the review queue are ingestion's.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Any, cast

from pfm.audit.application.services import SYSTEM
from pfm.common import fieldcrypt
from pfm.obligations.application import bills
from pfm.obligations.application.ports import BillRead
from pfm.obligations.infrastructure.models import Obligation, Occurrence

WINDOW_DAYS = 31


@dataclass(frozen=True)
class ReceiveResult:
    outcome: str  # recorded, needs_review, unrouted, ambiguous
    obligation_id: Any = None
    occurrence_id: Any = None


def route(read: BillRead) -> Obligation | None:
    """The one obligation this bill belongs to, or None."""
    active = Obligation.objects.filter(state="active")
    if read.consumer_number:
        index = fieldcrypt.blind_index("consumer", read.consumer_number)
        found = list(active.filter(consumer_ref_index=index))
        if len(found) == 1:
            return found[0]  # type: ignore[no-any-return]
        if len(found) > 1:
            return None
    if read.sender:
        found = list(active.filter(watched_sender__iexact=read.sender))
        if len(found) == 1:
            return found[0]  # type: ignore[no-any-return]
    return None


def pick_occurrence(ob: Obligation, due: dt.date) -> Occurrence | None:
    """The single open occurrence nearest the bill's due date; None if two are equally near."""
    lo, hi = due - dt.timedelta(days=WINDOW_DAYS), due + dt.timedelta(days=WINDOW_DAYS)
    rows = list(
        ob.occurrences.filter(state="expected", due_date__gte=lo, due_date__lte=hi).select_related(
            "obligation", "terms"
        )
    )
    if not rows:
        return None
    rows.sort(key=lambda o: abs((o.due_date - due).days))
    if len(rows) > 1 and abs((rows[0].due_date - due).days) == abs((rows[1].due_date - due).days):
        return None
    return cast("Occurrence | None", rows[0])


def receive_bill(read: BillRead) -> ReceiveResult:
    ob = route(read)
    if ob is None:
        return ReceiveResult("unrouted")
    occ = pick_occurrence(ob, read.due_date)
    if occ is None:
        return ReceiveResult("ambiguous", ob.id)
    data = bills.BillData(
        amount_due=read.amount_due,
        due_date=read.due_date,
        document_id=read.document_id,
        bill_number=read.bill_number,
        consumer_number=read.consumer_number,
        period_start=read.period_start,
        period_end=read.period_end,
        units_used=read.units_used,
        reading_previous=read.reading_previous,
        reading_current=read.reading_current,
        previous_balance=read.previous_balance,
        current_charges=read.current_charges,
        taxes=read.taxes,
        rebates=read.rebates,
        late_fees=read.late_fees,
        amount_after_due=read.amount_after_due,
        extras=dict(read.extras),
        components=list(read.components),
        reader_id=read.reader_id,
        reader_version=read.reader_version,
    )
    bill = bills.record(None, SYSTEM, occ, data, origin="email_reader", strict=False)
    outcome = "needs_review" if bill.status == "needs_review" else "recorded"
    return ReceiveResult(outcome, ob.id, occ.id)
