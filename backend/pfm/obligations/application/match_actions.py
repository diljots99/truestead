"""Owner actions on matching: manual and cash link, un-match, proposals, credits (FR-005..8)."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from django.db import transaction

from pfm.accounts.application import obligation_port
from pfm.audit.application.services import AuditActor
from pfm.common.api.paging import paginate
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import Actor
from pfm.ledger.application import obligation_port as ledger
from pfm.ledger.application.visibility import can_see
from pfm.obligations.application import (
    feed,
    generation,
    matching,
    obligations,
    read_model,
    visibility,
)
from pfm.obligations.infrastructure.models import (
    MatchProposal,
    ObligationMatch,
    Occurrence,
    PaymentCredit,
)


def match_json(m: ObligationMatch) -> dict[str, Any]:
    return {
        "id": str(m.id),
        "occurrence_id": str(m.occurrence_id),
        "entry_id": str(m.entry_id),
        "line_id": str(m.line_id),
        "amount": read_model.money_json(m.amount, m.currency),
        "how": m.how,
        "reasons": [str(r) for r in m.reasons],
        "state": m.state,
    }


def proposal_json(p: MatchProposal) -> dict[str, Any]:
    return {
        "id": str(p.id),
        "occurrence_id": str(p.occurrence_id),
        "entry_id": str(p.entry_id),
        "line_id": str(p.line_id),
        "proposed_amount": read_model.money_json(p.proposed_amount),
        "reasons": [str(r) for r in p.reasons],
        "ambiguity_group": str(p.ambiguity_group) if p.ambiguity_group else None,
    }


def credit_json(c: PaymentCredit) -> dict[str, Any]:
    return {
        "id": str(c.id),
        "obligation_id": str(c.obligation_id),
        "payee_label": c.obligation.payee_label,
        "amount": read_model.money_json(c.amount),
        "state": c.state,
    }


@transaction.atomic
def manual_match(
    actor: Actor,
    audit: AuditActor,
    occ: Occurrence,
    entry_id: uuid.UUID,
    line_id: uuid.UUID,
    amount: Decimal,
) -> ObligationMatch:
    feed.refuse_if_owned(occ)
    line = ledger.get_line(line_id)
    if line is None or line.entry_id != entry_id or not can_see(actor, line.ledger_account_id):
        raise NotVisible("No such payment.")
    cash = obligation_port.is_cash_account(line.ledger_account_id)
    how = "cash_link" if cash else "manual"
    return matching.create_match(
        occ, entry_id, line_id, amount, how, ["Linked by you"], audit, str(actor.user_id)
    )


def get_match(actor: Actor, match_id: uuid.UUID) -> ObligationMatch:
    row = (
        ObligationMatch.objects.select_related("occurrence__obligation", "occurrence__terms")
        .filter(id=match_id)
        .first()
    )
    if row is None or not visibility.can_see(actor, row.occurrence.obligation_id):
        raise NotVisible("No such match.")
    return row  # type: ignore[no-any-return]


@transaction.atomic
def unmatch(actor: Actor, audit: AuditActor, match_id: uuid.UUID) -> ObligationMatch:
    row = get_match(actor, match_id)
    return matching.void_match(row, "owner", audit, str(actor.user_id))


def open_proposals(actor: Actor, cursor: str | None) -> tuple[list[MatchProposal], str | None]:
    rows = MatchProposal.objects.filter(
        state="open", occurrence__obligation__in=visibility.visible_obligations(actor)
    ).order_by("-created_at", "id")
    return paginate(rows, cursor)


def _proposal(actor: Actor, proposal_id: uuid.UUID) -> MatchProposal:
    row = (
        MatchProposal.objects.select_related("occurrence__obligation", "occurrence__terms")
        .filter(id=proposal_id, state="open")
        .first()
    )
    if row is None or not visibility.can_see(actor, row.occurrence.obligation_id):
        raise NotVisible("No such proposal.")
    return row  # type: ignore[no-any-return]


@transaction.atomic
def accept_proposal(actor: Actor, audit: AuditActor, proposal_id: uuid.UUID) -> ObligationMatch:
    p = _proposal(actor, proposal_id)
    match = matching.create_match(
        p.occurrence,
        p.entry_id,
        p.line_id,
        p.proposed_amount,
        "confirmed_proposal",
        [str(r) for r in p.reasons],
        audit,
        str(actor.user_id),
    )
    p.state = "accepted"
    p.save()
    return match


def reject_proposal(actor: Actor, proposal_id: uuid.UUID) -> None:
    p = _proposal(actor, proposal_id)
    p.state = "rejected"
    p.save()


def list_credits(actor: Actor) -> list[PaymentCredit]:
    return list(
        PaymentCredit.objects.filter(
            state="open", obligation__in=visibility.visible_obligations(actor)
        ).select_related("obligation")
    )


@transaction.atomic
def assign_credit(
    actor: Actor, credit_id: uuid.UUID, occurrence_id: uuid.UUID | None, dismiss: bool
) -> PaymentCredit:
    credit = (
        PaymentCredit.objects.select_related("obligation")
        .filter(id=credit_id, state="open")
        .first()
    )
    if credit is None or not visibility.can_see(actor, credit.obligation_id):
        raise NotVisible("No such credit.")
    if dismiss:
        credit.state = "dismissed"
    else:
        target = obligations.get_occurrence(actor, occurrence_id) if occurrence_id else None
        if target is None or target.obligation_id != credit.obligation_id:
            raise Problem("Choose another bill of the same payee.", code="invalid_occurrence")
        if target.state in ("waived", "cancelled", "skipped"):
            raise Conflict("That bill is no longer due.")
        credit.state, credit.assigned_to_occurrence = "assigned", target
        generation.log(target, "match_added", {"credit": str(credit.id)}, str(actor.user_id))
    credit.save()
    return credit  # type: ignore[no-any-return]
