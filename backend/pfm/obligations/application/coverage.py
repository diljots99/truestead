"""Advance coverage: one payment covering several consecutive occurrences (FR-004c, R7)."""

from __future__ import annotations

import uuid
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor
from pfm.common.clock import get_clock
from pfm.common.money import Money
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import Actor
from pfm.obligations.application import audit_events as ae
from pfm.obligations.application import generation, read_model, reminders, visibility
from pfm.obligations.domain import advance
from pfm.obligations.infrastructure.models import (
    AdvanceCoverage,
    AdvanceCoverageItem,
    MatchEvent,
    Obligation,
    ObligationMatch,
    Occurrence,
)


class CoverageOverlap(Conflict):
    code = "coverage_overlap"
    title = "Those months are already covered"


@transaction.atomic
def create(
    actor: Actor,
    audit: AuditActor,
    ob: Obligation,
    match_id: uuid.UUID,
    first_occurrence_id: uuid.UUID,
    periods: int,
    offer_text: str | None = None,
    offer_paid: int | None = None,
    offer_free: int | None = None,
) -> AdvanceCoverage:
    if not 2 <= periods <= 60:
        raise Problem("Cover between 2 and 60 periods.", code="invalid_periods")
    match = (
        ObligationMatch.objects.filter(id=match_id, state="active")
        .select_related("occurrence")
        .first()
    )
    if match is None or match.occurrence.obligation_id != ob.id:
        raise NotVisible("No such payment for this obligation.")
    if AdvanceCoverage.objects.filter(match=match, state="active").exists():
        raise CoverageOverlap("That payment already covers other periods.")
    first = Occurrence.objects.filter(id=first_occurrence_id, obligation=ob).first()
    if first is None:
        raise NotVisible("No such occurrence.")
    rows = list(
        Occurrence.objects.filter(obligation=ob, due_date__gte=first.due_date)
        .select_related("obligation", "terms")
        .order_by("due_date")[:periods]
    )
    if len(rows) < periods:
        raise Problem("There are not enough upcoming periods yet.", code="not_enough_periods")
    if any(r.state in ("waived", "cancelled", "skipped") for r in rows):
        raise Problem(
            "A skipped, waived or cancelled period cannot be covered.", code="invalid_periods"
        )
    if AdvanceCoverageItem.objects.filter(occurrence__in=rows, active=True).exists():
        raise CoverageOverlap("Some of those months are already covered.")
    try:
        allocations = advance.allocate(match.amount, periods, offer_paid, offer_free)
    except advance.OfferMismatch as exc:
        raise Problem(str(exc), code="invalid_offer") from exc
    cov = AdvanceCoverage.objects.create(
        obligation=ob,
        match=match,
        total_paid=match.amount,
        periods_covered=periods,
        offer_text=offer_text,
        offer_paid_periods=offer_paid,
        offer_free_periods=offer_free,
        effective_per_period=advance.effective_per_period(match.amount, periods),
    )
    for occ, alloc in zip(rows, allocations, strict=True):
        AdvanceCoverageItem.objects.create(
            coverage=cov,
            occurrence=occ,
            allocated_amount=alloc.amount,
            is_free_period=alloc.is_free_period,
        )
        generation.log(occ, "coverage_added", {"coverage": str(cov.id)}, str(actor.user_id))
        reminders.cancel_occurrence(occ, "covered")
    ae.audit(
        ae.COVERAGE_CREATED,
        "advance_coverage",
        cov.id,
        None,
        {"periods": periods, "offer": offer_text},
        audit,
    )
    return cov  # type: ignore[no-any-return]


@transaction.atomic
def void(actor: Actor, audit: AuditActor, coverage_id: uuid.UUID) -> AdvanceCoverage:
    cov = (
        AdvanceCoverage.objects.select_related("obligation", "match").filter(id=coverage_id).first()
    )
    if cov is None or not visibility.can_see(actor, cov.obligation_id):
        raise NotVisible("No such coverage.")
    return _void(cov, audit, void_match=True)


def _void(cov: AdvanceCoverage, audit: AuditActor, void_match: bool) -> AdvanceCoverage:
    if cov.state == "voided":
        return cov
    cov.state = "voided"
    cov.save()
    occs = [i.occurrence for i in cov.items.select_related("occurrence")]
    cov.items.update(active=False)
    for occ in occs:
        generation.log(occ, "coverage_voided", {"coverage": str(cov.id)})
    if void_match and cov.match.state == "active":
        cov.match.state = "voided"
        cov.match.save()
        MatchEvent.objects.create(
            match=cov.match, event="voided", cause="coverage_removed", at=get_clock().now()
        )
    for occ in Occurrence.objects.filter(id__in=[o.id for o in occs]).select_related(
        "obligation", "terms"
    ):
        reminders.schedule_occurrence(occ)
    ae.audit(
        ae.COVERAGE_VOIDED,
        "advance_coverage",
        cov.id,
        {"state": "active"},
        {"state": "voided"},
        audit,
    )
    return cov


def void_for_match(match: ObligationMatch, audit: AuditActor) -> None:
    """A payment was un-matched or reversed: any coverage it paid for goes with it."""
    for cov in AdvanceCoverage.objects.filter(match=match, state="active").select_related("match"):
        _void(cov, audit, void_match=False)


def coverage_json(cov: AdvanceCoverage) -> dict[str, Any]:
    cur = cov.match.currency
    return {
        "id": str(cov.id),
        "total_paid": read_model.money_json(cov.total_paid, cur),
        "periods_covered": cov.periods_covered,
        "offer_text": cov.offer_text,
        "effective_per_period": {
            "amount": Money(cov.effective_per_period, cur).as_string(),
            "currency": cur,
        },
        "state": cov.state,
        "items": [
            {
                "occurrence_id": str(i.occurrence_id),
                "due_date": i.occurrence.due_date.isoformat(),
                "allocated": read_model.money_json(i.allocated_amount, cur),
                "is_free_period": i.is_free_period,
            }
            for i in cov.items.select_related("occurrence").order_by("occurrence__due_date")
        ],
    }
