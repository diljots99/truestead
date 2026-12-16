"""Read models: occurrence summaries with computed status (research R4). Nothing here is stored."""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Iterable
from decimal import Decimal
from typing import Any

from django.db.models import Sum

from pfm.accounts.application import obligation_port
from pfm.common.money import Money
from pfm.obligations.domain.display_status import Status, display_status
from pfm.obligations.infrastructure.models import (
    AdvanceCoverageItem,
    Mandate,
    ObligationMatch,
    Occurrence,
    PaymentCredit,
)


def iso(day: dt.date | None) -> str | None:
    return None if day is None else day.isoformat()


def money_json(amount: Decimal | None, currency: str = "INR") -> dict[str, str] | None:
    return (
        None
        if amount is None
        else {"amount": Money(amount, currency).as_string(), "currency": currency}
    )


def matched_totals(ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, Decimal]:
    ids = list(ids)
    rows = (
        ObligationMatch.objects.filter(occurrence_id__in=list(ids), state="active")
        .values("occurrence_id")
        .annotate(total=Sum("amount"))
    )
    totals = {r["occurrence_id"]: r["total"] for r in rows}
    # An excess payment assigned to this occurrence still comes from a real matched line.
    credits = (
        PaymentCredit.objects.filter(assigned_to_occurrence_id__in=list(ids), state="assigned")
        .values("assigned_to_occurrence_id")
        .annotate(total=Sum("amount"))
    )
    for r in credits:
        key = r["assigned_to_occurrence_id"]
        totals[key] = totals.get(key, Decimal(0)) + r["total"]
    return totals


def coverage_map(ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, uuid.UUID]:
    rows = AdvanceCoverageItem.objects.filter(occurrence_id__in=list(ids), active=True)
    return {r.occurrence_id: r.coverage_id for r in rows}


def status_of(
    occ: Occurrence, matched: Decimal, covered: bool, today: dt.date, owned: bool
) -> Status:
    total = (occ.owner_paid_amount or Decimal(0)) if owned else matched
    return display_status(occ.state, occ.amount, total, covered, occ.due_date, today)


def recent_range(obligation_id: uuid.UUID, before: dt.date) -> dict[str, Any] | None:
    amounts = list(
        Occurrence.objects.filter(
            obligation_id=obligation_id,
            amount_basis="received",
            due_date__lt=before,
            amount__isnull=False,
        )
        .order_by("-due_date")
        .values_list("amount", flat=True)[:6]
    )
    if not amounts:
        return None
    return {"low": money_json(min(amounts)), "high": money_json(max(amounts))}


def summaries(occurrences: Iterable[Occurrence], today: dt.date) -> list[dict[str, Any]]:
    rows = list(occurrences)
    ids = [o.id for o in rows]
    matched, covered = matched_totals(ids), coverage_map(ids)
    limits: dict[uuid.UUID, Decimal | None] = {}
    for m in Mandate.objects.filter(
        state="active", obligation_id__in={o.obligation_id for o in rows}
    ):
        if m.max_amount is not None:  # pragma: no branch
            limits[m.obligation_id] = min(limits.get(m.obligation_id) or m.max_amount, m.max_amount)
    out = []
    for occ in rows:
        ob, terms = occ.obligation, occ.terms
        st = status_of(
            occ, matched.get(occ.id, Decimal(0)), occ.id in covered, today, bool(ob.owner_module)
        )
        limit = limits.get(ob.id)
        out.append(
            {
                "id": str(occ.id),
                "obligation_id": str(ob.id),
                "payee_label": ob.payee_label,
                "kind": ob.kind,
                "source": ob.source,
                "due_date": occ.due_date.isoformat(),
                "period_start": iso(occ.period_start),
                "period_end": iso(occ.period_end),
                "amount": money_json(occ.amount, terms.currency),
                "amount_basis": occ.amount_basis,
                "recent_range": recent_range(ob.id, occ.due_date) if occ.amount is None else None,
                "status": st.status,
                "days_overdue": st.days_overdue,
                "remainder": money_json(st.remainder, terms.currency),
                "paying_account_label": (
                    obligation_port.label(terms.paying_account_id)
                    if terms.paying_account_id
                    else None
                ),
                "payment_method": terms.payment_method,
                "responsible_person_id": str(terms.responsible_person_id),
                "above_mandate_limit": bool(
                    limit is not None and occ.amount is not None and occ.amount > limit
                ),
                "paid_in_advance_coverage_id": str(covered[occ.id]) if occ.id in covered else None,
            }
        )
    return out
