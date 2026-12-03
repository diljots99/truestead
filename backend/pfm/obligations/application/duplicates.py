"""Duplicate detection and merge (FR-002). The externally owned obligation is the one kept."""

from __future__ import annotations

import uuid
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import Actor
from pfm.obligations.application import audit_events as ae
from pfm.obligations.application import visibility
from pfm.obligations.domain import duplicates as scoring
from pfm.obligations.infrastructure.models import DuplicateCandidate, Obligation


class DuplicateFound(Problem):
    status = 409
    code = "probable_duplicate"
    title = "This looks like something you already track"


def facts_of(ob: Obligation) -> scoring.Facts:
    terms = visibility.latest_terms(ob.id)
    return scoring.Facts(
        ob.kind,
        ob.payee_label,
        terms.amount,
        (ob.linked_type, str(ob.linked_id)) if ob.linked_type and ob.linked_id else None,
        ob.watched_sender,
        bytes(ob.consumer_ref_index) if ob.consumer_ref_index else None,
    )


def find(
    facts: scoring.Facts, exclude: uuid.UUID | None = None
) -> list[tuple[Obligation, list[str]]]:
    found = []
    for ob in Obligation.objects.filter(state="active").exclude(id=exclude):
        total, reasons = scoring.score(facts, facts_of(ob))
        if scoring.is_probable(total):
            found.append((ob, reasons))
    return found


def record(new: Obligation, others: list[tuple[Obligation, list[str]]]) -> None:
    for other, reasons in others:
        a, b = sorted((new, other), key=lambda o: str(o.id))
        DuplicateCandidate.objects.get_or_create(
            obligation_a=a,
            obligation_b=b,
            defaults={"score": scoring.score(facts_of(a), facts_of(b))[0], "reasons": reasons},
        )


def candidate_json(c: DuplicateCandidate) -> dict[str, Any]:
    return {
        "id": str(c.id),
        "obligation_a": str(c.obligation_a_id),
        "obligation_b": str(c.obligation_b_id),
        "reasons": list(c.reasons),
    }


def candidates_for(actor: Actor, obligation_id: uuid.UUID) -> list[dict[str, Any]]:
    visibility.get_obligation(actor, obligation_id)
    rows = DuplicateCandidate.objects.filter(state="open").filter(
        obligation_a_id=obligation_id
    ) | DuplicateCandidate.objects.filter(state="open", obligation_b_id=obligation_id)
    return [candidate_json(c) for c in rows]


def _get(actor: Actor, candidate_id: uuid.UUID) -> DuplicateCandidate:
    row = (
        DuplicateCandidate.objects.select_related("obligation_a", "obligation_b")
        .filter(id=candidate_id, state="open")
        .first()
    )
    if row is None or not (
        visibility.can_see(actor, row.obligation_a_id)
        and visibility.can_see(actor, row.obligation_b_id)
    ):
        raise NotVisible("No such candidate.")
    return row  # type: ignore[no-any-return]


@transaction.atomic
def merge(actor: Actor, audit: AuditActor, candidate_id: uuid.UUID) -> Obligation:
    row = _get(actor, candidate_id)
    a, b = row.obligation_a, row.obligation_b
    if a.owner_module and b.owner_module:
        raise Conflict("Both belong to other features, so neither can be merged away.")
    keep, drop = (b, a) if b.owner_module and not a.owner_module else (a, b)
    drop.state, drop.merged_into = "archived", keep.id
    drop.save()
    from pfm.obligations.application import reminders

    for occ in drop.occurrences.filter(state="expected"):
        reminders.cancel_occurrence(occ, "merged")
    row.state = "merged"
    row.save()
    ae.audit(ae.OBLIGATION_MERGED, "obligation", keep.id, {"archived": str(drop.id)}, None, audit)
    return keep


def dismiss(actor: Actor, candidate_id: uuid.UUID) -> None:
    row = _get(actor, candidate_id)
    row.state = "dismissed"
    row.save()
