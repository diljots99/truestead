"""TransferLinkService: link the two sides of a transfer, and undo it (FR-023, FR-024, R8).

Linking is one transaction: move any side recorded as income or expense onto Transfer in transit
(an F01 reclassification, never an edit), post the difference between what left and what arrived
as a fee, add the ledger link, and write the match and its audit record. Unlinking appends an
unlink row and reverses the fee; the reclassifications stay.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from django.db import transaction

from pfm.accounts.application import candidates
from pfm.accounts.application import events as account_events
from pfm.accounts.application.candidates import Loaded
from pfm.accounts.application.errors import OwnerOnly
from pfm.accounts.infrastructure import repositories
from pfm.accounts.infrastructure.models import (
    TransferMatch,
    TransferMatchEvent,
    TransferProposal,
)
from pfm.audit.application.services import AuditActor, record_audit
from pfm.common import events
from pfm.common.clock import get_clock
from pfm.common.money import Money
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import Actor, current_tenant
from pfm.ledger.application import accounts_port
from pfm.ledger.application.posting import PostingContext


class NotOwnAccounts(Problem):
    code = "not_own_accounts"
    title = "Both entries must be on your own accounts"


class SameAccount(Problem):
    code = "same_account"
    title = "A transfer needs two different accounts"


class AlreadyLinked(Problem):
    status = 409
    code = "already_linked"
    title = "One of these entries is already linked"


class DirectionMismatch(Problem):
    code = "direction_mismatch"
    title = "The money didn't go that way"


class AmountMismatch(Problem):
    code = "amount_mismatch"
    title = "The amounts don't fit one transfer"


class ProposalClosed(Conflict):
    code = "proposal_closed"
    title = "This proposal is no longer open"


@dataclass(frozen=True)
class BulkOutcome:
    proposal_id: uuid.UUID
    outcome: str  # linked | stale | failed
    match_id: uuid.UUID | None = None
    problem: Problem | None = None


def _derived(audit: AuditActor) -> PostingContext:
    return accounts_port.derived_context(audit, "transfer linking")


def _require_owner(actor: Actor) -> None:
    if not actor.is_owner:
        raise OwnerOnly("Ask the household owner to link transfers.")


def _check_pair(outflow: Loaded, inflow: Loaded) -> Money | None:
    """The reasons a pair can't be linked, or the fee left over when it can."""
    if not outflow.source.is_outflow or inflow.source.is_outflow:
        raise DirectionMismatch("Pick the entry the money left from, then the one it arrived in.")
    if outflow.account.id == inflow.account.id:
        raise SameAccount("The money can't leave and arrive in the same account.")
    difference = outflow.candidate.amount - inflow.candidate.amount
    if difference.amount < 0:
        raise AmountMismatch("More arrived than left, so these can't be one transfer.")
    return None if difference.is_zero() else difference


@transaction.atomic
def link(
    actor: Actor,
    audit: AuditActor,
    outflow: Loaded,
    inflow: Loaded,
    *,
    method: str,
    proposal: TransferProposal | None = None,
    fee_category_id: uuid.UUID | None = None,
) -> TransferMatch:
    """Link one outflow and one inflow. All or nothing."""
    _require_owner(actor)
    fee = _check_pair(outflow, inflow)
    for side in (outflow, inflow):
        if accounts_port.is_linked(side.candidate.entry_id):
            raise AlreadyLinked("One of these entries is already linked as a transfer.")
    label = f"{outflow.account.nickname} to {inflow.account.nickname}"
    ctx = _derived(audit)
    moved: list[uuid.UUID] = []
    for side in (outflow, inflow):
        if side.source.other_side != "transit":
            moved.append(
                accounts_port.move_to_transit(
                    actor,
                    side.candidate.entry_id,
                    side.source.other_line_no,
                    f"Linked as a transfer: {label}",
                    ctx,
                )
            )
    fee_entry_id = None
    if fee is not None:
        fee_entry_id = accounts_port.post_transfer_fee(
            actor,
            on=outflow.candidate.date,
            amount=fee,
            category_id=fee_category_id or accounts_port.default_fee_category_id(),
            description=f"Transfer fee: {label}",
            ctx=ctx,
        )
    link_id = accounts_port.link_pair(
        actor, outflow.candidate.entry_id, inflow.candidate.entry_id, audit
    )
    match: TransferMatch = TransferMatch.objects.create(
        outflow_entry_id=outflow.candidate.entry_id,
        inflow_entry_id=inflow.candidate.entry_id,
        entry_link_id=link_id,
        method=method,
        proposal=proposal,
        fee_entry_id=fee_entry_id,
        reclassification_entry_ids=moved,
        created_by=audit.actor_id,
    )
    _event(match, "linked", audit)
    events.publish(
        account_events.TransferLinked(
            current_tenant().id,
            (outflow.account.id, inflow.account.id),
            (outflow.candidate.entry_id, inflow.candidate.entry_id),
        )
    )
    if proposal is not None:
        proposal.state = TransferProposal.State.CONFIRMED
        proposal.decided_at = get_clock().now()
        proposal.decided_by = audit.actor_id
        proposal.save()
    _mark_competitors_stale(outflow, inflow, except_id=proposal.id if proposal else None)
    record_audit(
        audit,
        {"auto": "auto_link", "proposal": "confirm", "manual": "manual_link"}[method],
        "transfer_match",
        match.id,
        after={
            "outflow_entry_id": str(match.outflow_entry_id),
            "inflow_entry_id": str(match.inflow_entry_id),
            "fee_entry_id": str(fee_entry_id) if fee_entry_id else None,
            "reclassifications": [str(i) for i in moved],
        },
    )
    return match


def _event(match: TransferMatch, action: str, audit: AuditActor, **extra: object) -> None:
    TransferMatchEvent.objects.create(
        match=match,
        action=action,
        recorded_at=get_clock().now(),
        recorded_by=audit.actor_id,
        **extra,
    )


def _mark_competitors_stale(
    outflow: Loaded, inflow: Loaded, *, except_id: uuid.UUID | None
) -> None:
    """Other open proposals that use either line can no longer be confirmed."""
    from django.db.models import Q

    rows = TransferProposal.objects.filter(
        Q(outflow_line_id=outflow.candidate.line_id) | Q(inflow_line_id=inflow.candidate.line_id),
        state=TransferProposal.State.OPEN,
    )
    if except_id is not None:
        rows = rows.exclude(id=except_id)
    rows.update(state=TransferProposal.State.STALE)


def _sides(proposal: TransferProposal) -> tuple[Loaded, Loaded] | None:
    outflows, inflows = candidates.load()
    out = next((o for o in outflows if o.candidate.line_id == proposal.outflow_line_id), None)
    inn = next((i for i in inflows if i.candidate.line_id == proposal.inflow_line_id), None)
    return (out, inn) if out is not None and inn is not None else None


def get_proposal(proposal_id: uuid.UUID) -> TransferProposal:
    row: TransferProposal | None = TransferProposal.objects.filter(id=proposal_id).first()
    if row is None:
        raise NotVisible("No such proposal.")
    return row


def confirm(
    actor: Actor,
    audit: AuditActor,
    proposal_id: uuid.UUID,
    fee_category_id: uuid.UUID | None = None,
) -> TransferMatch:
    _require_owner(actor)
    proposal = get_proposal(proposal_id)
    if proposal.state != TransferProposal.State.OPEN:
        raise ProposalClosed("This proposal was already handled or is out of date.")
    sides = _sides(proposal)
    if sides is None:
        proposal.state = TransferProposal.State.STALE
        proposal.save()
        raise ProposalClosed("One of these entries has changed, so the proposal is out of date.")
    return link(
        actor,
        audit,
        sides[0],
        sides[1],
        method="proposal",
        proposal=proposal,
        fee_category_id=fee_category_id,
    )


def bulk_confirm(
    actor: Actor, audit: AuditActor, proposal_ids: list[uuid.UUID]
) -> list[BulkOutcome]:
    """Confirm up to 200 proposals, each in its own transaction, and say what happened to each."""
    _require_owner(actor)
    if not 1 <= len(proposal_ids) <= 200:
        raise Problem("Confirm between 1 and 200 proposals at a time.")
    results: list[BulkOutcome] = []
    for proposal_id in proposal_ids:
        try:
            match = confirm(actor, audit, proposal_id)
        except ProposalClosed:
            results.append(BulkOutcome(proposal_id, "stale"))
        except Problem as problem:
            results.append(BulkOutcome(proposal_id, "failed", problem=problem))
        else:
            results.append(BulkOutcome(proposal_id, "linked", match.id))
    return results


def manual_link(
    actor: Actor,
    audit: AuditActor,
    outflow_entry_id: uuid.UUID,
    inflow_entry_id: uuid.UUID,
    fee_category_id: uuid.UUID | None = None,
) -> TransferMatch:
    """Link two entries the matcher didn't pair, such as a cheque that cleared a week later."""
    _require_owner(actor)
    outflows, inflows = candidates.load()
    out = next((o for o in outflows if o.candidate.entry_id == outflow_entry_id), None)
    inn = next((i for i in inflows if i.candidate.entry_id == inflow_entry_id), None)
    if out is None or inn is None:
        for entry_id in (outflow_entry_id, inflow_entry_id):
            if accounts_port.is_linked(entry_id):
                raise AlreadyLinked("One of these entries is already linked as a transfer.")
        flipped_out = next((i for i in inflows if i.candidate.entry_id == outflow_entry_id), None)
        flipped_in = next((o for o in outflows if o.candidate.entry_id == inflow_entry_id), None)
        if flipped_out is not None or flipped_in is not None:
            raise DirectionMismatch(
                "Pick the entry the money left from, then the one it arrived in."
            )
        raise NotOwnAccounts(
            "Both entries must be on your own accounts and not already a transfer."
        )
    return link(actor, audit, out, inn, method="manual", fee_category_id=fee_category_id)


def get_match(match_id: uuid.UUID) -> TransferMatch:
    row: TransferMatch | None = TransferMatch.objects.filter(id=match_id).first()
    if row is None:
        raise NotVisible("No such match.")
    return row


@transaction.atomic
def review(actor: Actor, audit: AuditActor, match: TransferMatch) -> TransferMatch:
    """Keep an automatic link after looking at it."""
    _require_owner(actor)
    if match.state != TransferMatch.State.LINKED:
        raise Conflict("This transfer is no longer linked.")
    if match.reviewed_at is None:
        match.reviewed_at = get_clock().now()
        match.save()
        _event(match, "reviewed", audit)
        record_audit(audit, "review", "transfer_match", match.id)
    return match


@transaction.atomic
def unlink(actor: Actor, audit: AuditActor, match: TransferMatch, reason: str) -> TransferMatch:
    """Undo a link: both sides become one-sided transfers again and any fee entry is reversed.
    The reclassifications made when linking stay, as the entries really were transfers."""
    _require_owner(actor)
    if len(reason.strip()) < 3:
        raise Problem("Say why you are unlinking these entries (at least 3 characters).")
    if match.state != TransferMatch.State.LINKED:
        raise Conflict("This transfer is already unlinked.")
    unlink_id = accounts_port.unlink_pair(match.entry_link_id, reason, actor, audit)
    reversal_id = None
    if match.fee_entry_id is not None:
        reversal_id = accounts_port.reverse_entry(
            actor, match.fee_entry_id, f"Transfer unlinked: {reason}", _derived(audit)
        )
    match.state = TransferMatch.State.UNLINKED
    match.save()
    entry_ids = (match.outflow_entry_id, match.inflow_entry_id)
    touched = accounts_port.ledger_accounts_of_entries(
        entry_ids, [a.ledger_account_id for a in repositories.accounts()]
    )
    events.publish(
        account_events.TransferUnlinked(
            current_tenant().id,
            tuple(a.id for a in repositories.accounts_by_ledger_ids(touched.values()).values()),
            entry_ids,
        )
    )
    _event(
        match,
        "unlinked",
        audit,
        unlink_entry_link_id=unlink_id,
        fee_reversal_entry_id=reversal_id,
        reason=reason,
    )
    record_audit(
        audit,
        "unlink",
        "transfer_match",
        match.id,
        after={
            "reason": reason,
            "fee_reversal_entry_id": str(reversal_id) if reversal_id else None,
        },
    )
    return match
