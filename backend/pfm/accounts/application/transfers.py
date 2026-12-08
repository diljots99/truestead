"""TransferMatchingService: propose, and where certain link, own-account transfers (FR-021, R8).

Matching only reads the ledger and writes proposals, so it is safe to run as often as needed:
proposals are unique per pair of lines, a dismissed pair is never proposed again, and a run twice
over the same entries changes nothing.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from typing import Any

from django.conf import settings as django_settings
from django.db import connection, transaction

from pfm.accounts.application import balances, candidates, linking
from pfm.accounts.application import settings as account_settings
from pfm.accounts.application.errors import OwnerOnly
from pfm.accounts.domain import matching as m
from pfm.accounts.infrastructure import repositories
from pfm.accounts.infrastructure.models import TransferMatch, TransferProposal
from pfm.audit.application.services import SYSTEM, AuditActor, record_audit
from pfm.common.clock import get_clock
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application import membership
from pfm.identity.application.membership import Actor
from pfm.ledger.application import accounts_port
from pfm.ledger.application.visibility import get_visibility

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class RunResult:
    proposed: int
    auto_linked: int
    stale: int


def _lock_household() -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
            [f"transfer-matching:{membership.current_tenant().id}"],
        )


def run_matching(audit: AuditActor = SYSTEM) -> RunResult:
    """Find transfers among the household's accounts: link the certain ones, propose the rest."""
    with transaction.atomic():
        _lock_household()
        return _run(audit)


def _run(audit: AuditActor) -> RunResult:
    outflows, inflows = candidates.load()
    by_line = {c.candidate.line_id: c for c in (*outflows, *inflows)}
    by_pair = {
        (o.candidate.line_id, i.candidate.line_id): (o, i) for o in outflows for i in inflows
    }
    existing = {(p.outflow_line_id, p.inflow_line_id): p for p in TransferProposal.objects.all()}
    dismissed = {k for k, p in existing.items() if p.state == TransferProposal.State.DISMISSED}
    pairings = [
        p
        for p in m.pair_all(
            [o.candidate for o in outflows],
            [i.candidate for i in inflows],
            account_settings.match_settings(),
        )
        if p.key not in dismissed
    ]
    owner = membership.owner_actor()
    proposed = auto_linked = 0
    for decision in m.decide(pairings):
        pairing = decision.pairing
        out, inn = by_pair[pairing.key]
        if decision.auto_link and owner is not None:
            try:
                with transaction.atomic():
                    linking.link(owner, audit, out, inn, method="auto")
                auto_linked += 1
                continue
            except Problem as problem:  # fall back to asking the owner
                log.info("auto-link skipped: %s", problem.detail or problem.title)
        if _upsert_proposal(existing, decision, out, inn):
            proposed += 1
    stale = _mark_stale(set(by_line))
    return RunResult(proposed, auto_linked, stale)


def _upsert_proposal(
    existing: dict[tuple[uuid.UUID, uuid.UUID], TransferProposal],
    decision: m.Decision,
    out: candidates.Loaded,
    inn: candidates.Loaded,
) -> bool:
    """Create the proposal, or refresh an open or stale one. True when a new row was made."""
    pairing = decision.pairing
    reasons = [{"code": r.code, "value": r.value} for r in pairing.reasons]
    fee = pairing.fee_difference.amount if pairing.fee_difference else None
    row = existing.get(pairing.key)
    if row is None:
        TransferProposal.objects.create(
            outflow_line_id=out.candidate.line_id,
            inflow_line_id=inn.candidate.line_id,
            outflow_account=out.account,
            inflow_account=inn.account,
            reasons=reasons,
            fee_difference=fee,
        )
        return True
    if (
        row.state == TransferProposal.State.CONFIRMED
        and not TransferMatch.objects.filter(
            proposal=row, state=TransferMatch.State.LINKED
        ).exists()
    ):
        row.state = (
            TransferProposal.State.STALE
        )  # the match was unlinked: the pair may be asked again
    # dismissed pairs never get here, and a pair with a live link is not a candidate
    row.state = TransferProposal.State.OPEN
    row.reasons = reasons
    row.fee_difference = fee
    row.save()
    return False


def _mark_stale(candidate_lines: set[uuid.UUID]) -> int:
    """An open proposal is stale once either line is no longer an unlinked candidate."""
    stale = [
        p.id
        for p in TransferProposal.objects.filter(state=TransferProposal.State.OPEN)
        if p.outflow_line_id not in candidate_lines or p.inflow_line_id not in candidate_lines
    ]
    if stale:
        TransferProposal.objects.filter(id__in=stale).update(state=TransferProposal.State.STALE)
    return len(stale)


def queue_matching() -> None:
    """Run matching after the current transaction commits: on a worker if there is one, and
    inline if the broker is unreachable (matching is advisory, so a miss is only a delay)."""
    from pfm.accounts.infrastructure import tasks

    tenant_id = membership.current_tenant().id

    def start() -> None:
        try:
            if django_settings.CELERY_TASK_ALWAYS_EAGER:
                tasks.run_transfer_matching(str(tenant_id))
            else:
                tasks.run_transfer_matching.delay(str(tenant_id))
        except Exception:  # a broker outage must never break a posting
            log.warning("transfer matching could not be queued; the nightly sweep will run it")

    transaction.on_commit(start)


# ------------------------------------------------------------------ reading proposals


def _visible_accounts(actor: Actor) -> set[uuid.UUID] | None:
    visible = get_visibility().visible_ids(actor)
    if visible is None:
        return None
    return {a.id for a in repositories.accounts().filter(ledger_account_id__in=visible)}


def _seen_accounts(actor: Actor, tracked: dict[uuid.UUID, Any]) -> set[uuid.UUID] | None:
    """The accounts `actor` may see, from accounts already loaded (no second account query)."""
    visible = get_visibility().visible_ids(actor)
    if visible is None:
        return None
    return {a.id for ledger_id, a in tracked.items() if ledger_id in visible}


def list_proposals(actor: Actor, state: str) -> list[dict[str, Any]]:
    if state not in TransferProposal.State.values:
        raise Problem("State is open, confirmed, dismissed or stale.")
    rows = TransferProposal.objects.filter(state=state).select_related(
        "outflow_account", "inflow_account"
    )
    seen = _visible_accounts(actor)
    if seen is not None:
        rows = rows.filter(outflow_account_id__in=seen, inflow_account_id__in=seen)
    ordered = list(rows.order_by("-created_at", "id"))
    peers = _open_peers(ordered)
    if state != TransferProposal.State.OPEN:
        return [_proposal_json(p, {}, {}, peers) for p in ordered]
    # only the proposals' own lines are read, not every unlinked line on every account
    wanted = {line for p in ordered for line in (p.outflow_line_id, p.inflow_line_id)}
    outflows, inflows = candidates.load(line_ids=wanted)
    out = {o.candidate.line_id: o for o in outflows}
    inn = {i.candidate.line_id: i for i in inflows}
    return [_proposal_json(p, out, inn, peers) for p in ordered]


@dataclass(frozen=True)
class _Peers:
    """Open proposals grouped by each line, so competitors are found without a scan per row."""

    by_outflow: dict[uuid.UUID, list[uuid.UUID]]
    by_inflow: dict[uuid.UUID, list[uuid.UUID]]
    position: dict[uuid.UUID, int]  # place in the list, so competitors keep the list's order


def _open_peers(proposals: list[TransferProposal]) -> _Peers:
    by_outflow: dict[uuid.UUID, list[uuid.UUID]] = {}
    by_inflow: dict[uuid.UUID, list[uuid.UUID]] = {}
    position: dict[uuid.UUID, int] = {}
    for n, q in enumerate(proposals):
        if q.state == TransferProposal.State.OPEN:
            by_outflow.setdefault(q.outflow_line_id, []).append(q.id)
            by_inflow.setdefault(q.inflow_line_id, []).append(q.id)
            position[q.id] = n
    return _Peers(by_outflow, by_inflow, position)


def _proposal_json(
    p: TransferProposal,
    out: dict[uuid.UUID, candidates.Loaded],
    inn: dict[uuid.UUID, candidates.Loaded],
    peers: _Peers,
) -> dict[str, Any]:
    o, i = out.get(p.outflow_line_id), inn.get(p.inflow_line_id)
    sharing = {
        *peers.by_outflow.get(p.outflow_line_id, []),
        *peers.by_inflow.get(p.inflow_line_id, []),
    } - {p.id}
    competing = [str(q) for q in sorted(sharing, key=peers.position.__getitem__)]
    return {
        "id": str(p.id),
        "kind": p.kind,
        "outflow": candidates.side_json(o) if o else _closed_side(p.outflow_account, "out"),
        "inflow": candidates.side_json(i) if i else _closed_side(p.inflow_account, "in"),
        "fee_difference": balances.money_json(_fee(p, o)),
        "implied_rate": None if p.implied_rate is None else f"{p.implied_rate:f}",
        "reasons": p.reasons,
        "competing_proposal_ids": competing,
        "state": p.state,
    }


def _fee(p: TransferProposal, o: candidates.Loaded | None) -> Any:
    from pfm.common.money import Money

    if p.fee_difference is None:
        return None
    currency = o.candidate.amount.currency if o else "INR"
    return Money(p.fee_difference, currency)


def _closed_side(account: Any, direction: str) -> dict[str, Any]:
    """A side that is no longer an open candidate (linked or corrected): only its account."""
    return {
        "entry_id": None,
        "journal_line_id": None,
        "account": {
            "id": str(account.id),
            "nickname": account.nickname,
            "type": account.type,
            "last4": account.last4,
        },
        "entry_date": None,
        "amount": None,
        "description": "",
        "reference": None,
        "current_classification": "one_sided_transfer",
        "direction": direction,
    }


def dismiss(actor: Actor, audit: AuditActor, proposal_id: uuid.UUID) -> TransferProposal:
    if not actor.is_owner:
        raise OwnerOnly("Ask the household owner to review transfers.")
    proposal = linking.get_proposal(proposal_id)
    if proposal.state != TransferProposal.State.OPEN:
        raise Conflict("This proposal was already handled or is out of date.")
    proposal.state = TransferProposal.State.DISMISSED
    proposal.decided_at = get_clock().now()
    proposal.decided_by = audit.actor_id
    proposal.save()
    record_audit(
        audit,
        "dismiss",
        "transfer_proposal",
        proposal.id,
        after={
            "outflow_line_id": str(proposal.outflow_line_id),
            "inflow_line_id": str(proposal.inflow_line_id),
        },
    )
    return proposal


# ------------------------------------------------------------------ reading matches


def list_matches(
    actor: Actor, *, method: str | None, reviewed: bool | None, state: str
) -> list[dict[str, Any]]:
    if state not in TransferMatch.State.values:
        raise Problem("State is linked or unlinked.")
    if method is not None and method not in TransferMatch.Method.values:
        raise Problem("Method is auto, proposal or manual.")
    rows = TransferMatch.objects.filter(state=state)
    if method:
        rows = rows.filter(method=method)
    if reviewed is not None:
        rows = rows.filter(reviewed_at__isnull=not reviewed)
    # a transfer between accounts this member can't see stays hidden
    return [j for j in _matches_json(actor, list(rows.order_by("-created_at", "-id"))) if j]


def match_json(actor: Actor | None, match: TransferMatch) -> dict[str, Any]:
    [shown] = _matches_json(actor, [match])
    if shown is None:
        raise NotVisible("No such transfer.")
    return shown


def _matches_json(actor: Actor | None, matches: list[TransferMatch]) -> list[dict[str, Any] | None]:
    """Each match as JSON (None when hidden from `actor`), in a fixed number of queries."""
    if not matches:
        return []
    tracked = {a.ledger_account_id: a for a in repositories.accounts()}
    seen = _seen_accounts(actor, tracked) if actor is not None else None
    entry_ids = {e for m in matches for e in (m.outflow_entry_id, m.inflow_entry_id)}
    on = accounts_port.ledger_accounts_of_entries(entry_ids, tracked)
    owners = {entry_id: tracked[ledger_id] for entry_id, ledger_id in on.items()}
    lines = accounts_port.lines_of_entries(entry_ids)
    stored = accounts_port.references_for(entry_ids)
    shown: list[dict[str, Any] | None] = []
    for match in matches:
        entries = [match.outflow_entry_id, match.inflow_entry_id]
        if seen is not None and any(owners[e].id not in seen for e in entries if e in owners):
            shown.append(None)
            continue
        sides = [
            candidates.side_json_for_entry(
                e,
                owners[e],
                direction,
                lines.get((e, owners[e].ledger_account_id)),
                stored.get(e, []),
            )
            if e in owners
            else None
            for e, direction in zip(entries, ("out", "in"), strict=True)
        ]
        shown.append(_match_json(match, sides))
    return shown


def _match_json(match: TransferMatch, sides: list[dict[str, Any] | None]) -> dict[str, Any]:
    return {
        "id": str(match.id),
        "method": match.method,
        "kind": match.kind,
        "outflow": sides[0],
        "inflow": sides[1],
        "fee_entry_id": str(match.fee_entry_id) if match.fee_entry_id else None,
        "reclassification_entry_ids": [str(i) for i in match.reclassification_entry_ids],
        "realised_fx_entry_id": str(match.realised_fx_entry_id)
        if match.realised_fx_entry_id
        else None,
        "effective_rate": None,
        "reviewed_at": match.reviewed_at.isoformat() if match.reviewed_at else None,
        "state": match.state,
    }


def mark_line_as_transfer(
    actor: Actor, entry_id: uuid.UUID, line_no: int, audit: AuditActor = SYSTEM
) -> uuid.UUID:
    """Move one categorised line onto Transfer in transit so it counts as a transfer, not spending.

    Used by categorisation's "this is a transfer" decision; returns the new entry's id.
    """
    from pfm.ledger.application.posting import PostingContext

    return accounts_port.move_to_transit(
        actor, entry_id, line_no, "Marked as a transfer", PostingContext(actor=audit)
    )
