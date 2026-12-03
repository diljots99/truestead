"""Upcoming: everything due in one place (US1, FR-010, FR-011).

Overdue first, then by due date. The total covers known amounts only and says how many were
left out; a partly paid item counts only what is still owed.
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from pfm.common.api.paging import paginate
from pfm.common.clock import household_today
from pfm.common.money import Money
from pfm.identity.application.membership import Actor
from pfm.obligations.application import read_model, visibility
from pfm.obligations.infrastructure.models import Occurrence

OPEN = ("expected", "received", "overdue", "partly_paid")


def candidates(actor: Actor, today: dt.date, horizon_days: int) -> Any:
    end = today + dt.timedelta(days=horizon_days)
    return (
        Occurrence.objects.filter(
            obligation__in=visibility.visible_obligations(actor), due_date__lte=end
        )
        .select_related("obligation", "terms")
        .order_by("due_date", "obligation__payee_label")
    )


def _matches(row: dict[str, Any], f: dict[str, Any]) -> bool:
    return (
        (not f.get("status") or row["status"] in f["status"])
        and (not f.get("source") or row["source"] == f["source"])
        and (
            not f.get("responsible_person_id")
            or row["responsible_person_id"] == str(f["responsible_person_id"])
        )
    )


def totals(rows: list[dict[str, Any]]) -> tuple[Decimal, int]:
    known, unknown = Decimal(0), 0
    for row in rows:
        if row["status"] not in OPEN:
            continue
        due = row["remainder"] or row["amount"]
        if due is None:
            unknown += 1
        else:
            known += Decimal(due["amount"])
    return known, unknown


def upcoming(
    actor: Actor,
    horizon_days: int = 30,
    filters: dict[str, Any] | None = None,
    cursor: str | None = None,
) -> dict[str, Any]:
    f = filters or {}
    today = household_today()
    qs = candidates(actor, today, horizon_days)
    if f.get("account_id"):
        qs = qs.filter(terms__paying_account_id=f["account_id"])
    if f.get("category_id"):
        qs = qs.filter(obligation__category_id=f["category_id"])
    if f.get("property"):
        qs = qs.filter(obligation__property_label=f["property"])
    rows = [r for r in read_model.summaries(qs, today) if _matches(r, f)]
    wanted = f.get("status") or []
    rows = [
        r
        for r in rows
        if r["status"] in wanted
        or (
            not wanted
            and (
                r["status"] in OPEN
                or (
                    r["status"] in ("paid", "paid_in_advance")
                    and r["due_date"] >= today.isoformat()
                )
            )
        )
    ]
    rows.sort(key=lambda r: (r["status"] != "overdue", r["due_date"], r["payee_label"]))
    known, unknown = totals(rows)
    page: list[dict[str, Any]]
    page, nxt = paginate(rows, cursor)
    return {
        "items": page,
        "known_total": {"amount": Money(known, "INR").as_string(), "currency": "INR"},
        "unknown_amount_count": unknown,
        "next_cursor": nxt,
    }


def parse_uuid(value: str | None) -> uuid.UUID | None:
    return uuid.UUID(value) if value else None
