"""Occurrence generation: a rolling 12 months, regenerated from the change date (FR-001, T020).

Past rows are never regenerated. A terms change rewrites only open future occurrences from the
change date; future dates that fall off the new schedule are cancelled with a reason, never
deleted. Everything is idempotent: running it twice creates nothing new.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from django.db import IntegrityError, transaction

from pfm.common.clock import get_clock
from pfm.obligations.domain import schedule
from pfm.obligations.infrastructure.models import (
    Obligation,
    ObligationTerms,
    Occurrence,
    OccurrenceEvent,
)

HORIZON_MONTHS = 12
BACKFILL_DAYS = 31


def log(
    occurrence: Occurrence, event: str, detail: dict[str, object] | None = None, by: str = "system"
) -> None:
    OccurrenceEvent.objects.create(
        occurrence=occurrence, event=event, detail=detail or {}, at=get_clock().now(), by=by
    )


def horizon_end(today: dt.date) -> dt.date:
    return schedule.add_months(today, HORIZON_MONTHS)


def amount_for(terms: ObligationTerms) -> tuple[Decimal | None, str]:
    if terms.amount is not None:
        return terms.amount, "expected"
    if terms.estimate is not None:
        return terms.estimate, "estimated"
    return None, "expected"


def _spans(obligation: Obligation) -> list[tuple[ObligationTerms, dt.date | None]]:
    versions = list(obligation.terms.order_by("effective_from", "created_at"))
    return [
        (
            v,
            versions[i + 1].effective_from - dt.timedelta(days=1)
            if i + 1 < len(versions)
            else None,
        )
        for i, v in enumerate(versions)
    ]


def _wanted(obligation: Obligation, start: dt.date, end: dt.date) -> dict[dt.date, ObligationTerms]:
    """Due dates in [start, end] with the terms version that governs each."""
    if obligation.ended_on is not None:
        end = min(end, obligation.ended_on)
    wanted: dict[dt.date, ObligationTerms] = {}
    for terms, until in _spans(obligation):
        lo = max(start, terms.effective_from)
        hi = min(end, until) if until else end
        if lo > hi:
            continue
        for due in schedule.due_dates(
            terms.schedule_kind, terms.interval_n, terms.anchor_date, lo, hi
        ):
            wanted[due] = terms
    return wanted


def _create(obligation: Obligation, due: dt.date, terms: ObligationTerms) -> Occurrence | None:
    amount, basis = amount_for(terms)
    try:
        with transaction.atomic():
            occurrence = Occurrence.objects.create(
                obligation=obligation, due_date=due, amount=amount, amount_basis=basis, terms=terms
            )
    except IntegrityError:  # pragma: no cover - a concurrent run created it first
        return None
    log(occurrence, "generated", {"terms": str(terms.id)})
    return occurrence  # type: ignore[no-any-return]


def generate(obligation: Obligation, today: dt.date, backfill: bool = False) -> int:
    """Create the missing occurrences up to the horizon. Returns how many were created."""
    start = today - dt.timedelta(days=BACKFILL_DAYS) if backfill else today
    created = 0
    existing = set(
        obligation.occurrences.filter(due_date__gte=start).values_list("due_date", flat=True)
    )
    for due, terms in sorted(_wanted(obligation, start, horizon_end(today)).items()):
        if due not in existing and _create(obligation, due, terms) is not None:
            created += 1
    return created


def regenerate_from(obligation: Obligation, change_date: dt.date, today: dt.date) -> None:
    """Apply a terms change to open occurrences from `change_date` and fill the horizon."""
    wanted = _wanted(obligation, change_date, horizon_end(today))
    open_rows = obligation.occurrences.filter(due_date__gte=change_date, state="expected")
    for occ in open_rows:
        terms = wanted.get(occ.due_date)
        if terms is None:
            if (  # pragma: no branch
                not occ.matches.filter(state="active").exists()
                and not occ.coverage_items.filter(active=True).exists()
            ):
                occ.state, occ.waive_reason = "cancelled", "The schedule changed"
                occ.save()
                log(occ, "cancelled", {"reason": "schedule_changed"})
            continue
        amount, basis = amount_for(terms)
        if (occ.terms_id, occ.amount, occ.amount_basis) != (terms.id, amount, basis):
            occ.terms, occ.amount, occ.amount_basis = terms, amount, basis
            occ.save()
            log(occ, "amount_changed", {"terms": str(terms.id)})
    generate(obligation, today)


def generate_all(today: dt.date | None = None) -> int:
    from pfm.obligations.application import reminders

    day = today or get_clock().now().date()
    total = 0
    for obligation in Obligation.objects.filter(state="active"):
        made = generate(obligation, day)
        total += made
        if made:
            reminders.schedule_obligation(obligation, day)
    return total
