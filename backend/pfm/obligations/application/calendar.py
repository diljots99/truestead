"""Calendar month: occurrences grouped by day (US1)."""

from __future__ import annotations

import calendar
import datetime as dt
from typing import Any

from pfm.common.clock import household_today
from pfm.common.problems import Problem
from pfm.identity.application.membership import Actor
from pfm.obligations.application import read_model, visibility
from pfm.obligations.infrastructure.models import Occurrence


def parse_month(text: str) -> tuple[int, int]:
    try:
        year, month = (int(p) for p in text.split("-"))
        dt.date(year, month, 1)
    except ValueError as exc:
        raise Problem("Use a month like 2026-12.", code="invalid_month") from exc
    return year, month


def month(actor: Actor, text: str) -> dict[str, Any]:
    year, mon = parse_month(text)
    first = dt.date(year, mon, 1)
    last = dt.date(year, mon, calendar.monthrange(year, mon)[1])
    rows = read_model.summaries(
        Occurrence.objects.filter(
            obligation__in=visibility.visible_obligations(actor),
            due_date__gte=first,
            due_date__lte=last,
        )
        .select_related("obligation", "terms")
        .order_by("due_date", "obligation__payee_label"),
        household_today(),
    )
    days: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        days.setdefault(row["due_date"], []).append(row)
    return {
        "month": text,
        "days": [{"date": d, "occurrences": days[d]} for d in sorted(days)],
    }
