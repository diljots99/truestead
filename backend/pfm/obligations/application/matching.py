"""Matching posted payments to occurrences (FR-005, FR-006, FR-008, research R5).

Paid exists only through an active match to a posted ledger line. A fixed-amount obligation with
exactly one candidate is matched automatically (unless the household chose proposals only);
every other case becomes a proposal the owner decides on. Ambiguity always goes to the owner.
Obligations owned by loans or cards are never matched here.
"""

from __future__ import annotations

import datetime as dt
import logging
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from decimal import Decimal

from django.db import DatabaseError, transaction

from pfm.audit.application.services import SYSTEM, AuditActor
from pfm.common.clock import get_clock, household_today
from pfm.common.ids import uuid7
from pfm.common.problems import Conflict, Problem
from pfm.ledger.application import obligation_port as ledger
from pfm.obligations.application import audit_events as ae
from pfm.obligations.application import coverage, generation, read_model, reminders, settings
from pfm.obligations.application.feed import refuse_if_owned
from pfm.obligations.domain import matcher
from pfm.obligations.infrastructure.models import (
    MatchEvent,
    MatchProposal,
    ObligationMatch,
    Occurrence,
    PaymentCredit,
)

log = logging.getLogger(__name__)

_quiet: ContextVar[bool] = ContextVar("obligation_matching_quiet", default=False)


@contextmanager
def quiet() -> Iterator[None]:
    """No automatic matching while the owner is saying which bills a new entry paid."""
    token = _quiet.set(True)
    try:
        yield
    finally:
        _quiet.reset(token)


class LineAlreadyAllocated(Conflict):
    code = "line_already_allocated"
    title = "That payment is already used"


class UnknownLine(Problem):
    status = 404
    code = "not_found"
    title = "Not found"


def facts_of(occ: Occurrence, matched: Decimal = Decimal(0)) -> matcher.OccurrenceFacts:
    """What the matcher compares against: the amount still unpaid, once part is matched."""
    ob, terms = occ.obligation, occ.terms
    known = occ.amount if occ.amount_basis != "estimated" else None
    return matcher.OccurrenceFacts(
        str(occ.id),
        occ.due_date,
        known - matched if known is not None and 0 < matched < known else known,
        terms.amount_is_fixed,
        ob.payee_label,
        ob.payee_counterparty,
    )


def line_facts(line: ledger.PaymentLine) -> matcher.LineFacts:
    return matcher.LineFacts(
        str(line.line_id),
        str(line.entry_id),
        line.entry_date,
        line.amount,
        f"{line.description} {line.memo}",
        str(line.ledger_account_id),
    )


def allocated(line_id: uuid.UUID) -> Decimal:
    return sum(
        (m.amount for m in ObligationMatch.objects.filter(line_id=line_id, state="active")),
        Decimal(0),
    )


def open_occurrences(around: dt.date) -> list[Occurrence]:
    """Occurrences that could still receive a payment, due near `around`."""
    lo, hi = (
        around - dt.timedelta(days=matcher.WINDOW_DAYS),
        around + dt.timedelta(days=matcher.WINDOW_DAYS),
    )
    rows = Occurrence.objects.filter(
        due_date__gte=lo,
        due_date__lte=hi,
        state__in=["expected", "received"],
        obligation__state="active",
        obligation__owner_module__isnull=True,
    ).select_related("obligation", "terms")
    covered = read_model.coverage_map([o.id for o in rows])
    matched = read_model.matched_totals([o.id for o in rows])
    return [
        o
        for o in rows
        if o.id not in covered and (o.amount is None or matched.get(o.id, Decimal(0)) < o.amount)
    ]


def _propose(c: matcher.Candidate, group: uuid.UUID | None) -> MatchProposal | None:
    occ_id, line_id = uuid.UUID(c.occurrence_id), uuid.UUID(c.line_id)
    row, created = MatchProposal.objects.get_or_create(
        occurrence_id=occ_id,
        line_id=line_id,
        state="open",
        defaults={
            "entry_id": uuid.UUID(c.entry_id),
            "proposed_amount": c.amount,
            "score": c.score,
            "reasons": c.reasons,
            "ambiguity_group": group,
        },
    )
    return row if created else None


def evaluate(
    lines: list[ledger.PaymentLine], occurrences: list[Occurrence]
) -> list[matcher.Candidate]:
    found = []
    paid = read_model.matched_totals([o.id for o in occurrences])
    facts = {o.id: facts_of(o, paid.get(o.id, Decimal(0))) for o in occurrences}
    for line in lines:
        remaining = line.amount - allocated(line.line_id)
        if remaining <= 0:
            continue
        lf = line_facts(line)
        lf = matcher.LineFacts(
            lf.line_id, lf.entry_id, lf.entry_date, remaining, lf.text, lf.ledger_account
        )
        for occ in occurrences:
            cand = matcher.evaluate(facts[occ.id], lf)
            if cand is not None:
                found.append(cand)
    return found


def decide(cands: list[matcher.Candidate]) -> tuple[int, int]:
    """Auto-match or propose each candidate. Returns (matched, proposed)."""
    mode = settings.get_mode()
    by_line: dict[str, list[matcher.Candidate]] = {}
    by_occ: dict[str, list[matcher.Candidate]] = {}
    for c in cands:
        by_line.setdefault(c.line_id, []).append(c)
        by_occ.setdefault(c.occurrence_id, []).append(c)
    matched = proposed = 0
    for c in cands:
        occ = Occurrence.objects.select_related("obligation", "terms").get(id=c.occurrence_id)
        competing = len(by_line[c.line_id]) > 1 or len(by_occ[c.occurrence_id]) > 1
        if c.exact and not competing and occ.terms.amount_is_fixed and mode == "auto_fixed_single":
            create_match(
                occ,
                uuid.UUID(c.entry_id),
                uuid.UUID(c.line_id),
                c.amount,
                "auto",
                c.reasons,
                SYSTEM,
            )
            matched += 1
        else:
            group = uuid7() if competing else None
            if group is not None:  # keep one group id across the competing proposals
                existing = (
                    MatchProposal.objects.filter(state="open", ambiguity_group__isnull=False)
                    .filter(line_id=uuid.UUID(c.line_id))
                    .first()
                )
                group = existing.ambiguity_group if existing else group
            if _propose(c, group) is not None:  # pragma: no branch
                proposed += 1
    return matched, proposed


def process_entry(entry_id: uuid.UUID) -> tuple[int, int]:
    """Match or propose for one newly posted entry (a ledger event)."""
    lines = ledger.outgoing_lines_for_entry(entry_id)
    if not lines:
        return 0, 0
    around = lines[0].entry_date
    return decide(evaluate(lines, open_occurrences(around)))


def try_match_occurrence(occ: Occurrence) -> tuple[int, int]:
    """After an amount is received, look for payments already made (paid before the bill)."""
    if occ.obligation.owner_module:
        return 0, 0
    lo, hi = (
        occ.due_date - dt.timedelta(days=matcher.WINDOW_DAYS),
        occ.due_date + dt.timedelta(days=matcher.WINDOW_DAYS),
    )
    lines = ledger.outgoing_lines_between(lo, hi)
    fresh = Occurrence.objects.select_related("obligation", "terms").get(id=occ.id)
    return decide(evaluate(lines, [fresh]))


def on_entries_posted(event: object) -> None:
    """Ledger subscriber. Matching never blocks posting: a failure is logged and skipped."""
    from pfm.ledger.application.events import EntriesPosted

    assert isinstance(event, EntriesPosted)
    if _quiet.get() and event.kind != "reversal":
        return
    try:
        with transaction.atomic():
            if event.kind == "reversal":
                from pfm.obligations.application import reversal

                reversal.handle(event.entry_id)
            else:
                process_entry(event.entry_id)
    except (
        DatabaseError,
        Problem,
        ValueError,
    ):  # pragma: no cover - defensive: never block posting
        log.exception("obligation matching failed")


def on_entries_posted_batch(batch: list[object]) -> None:
    """The same for every entry of a bulk posting. One query shows whether any occurrence is open
    near these dates; when none is, no entry can match or be proposed and each is skipped."""
    from pfm.ledger.application.events import EntriesPosted

    events_ = [e for e in batch if isinstance(e, EntriesPosted)]
    window = dt.timedelta(days=matcher.WINDOW_DAYS)
    anything_open = Occurrence.objects.filter(
        due_date__gte=min(e.entry_date for e in events_) - window,
        due_date__lte=max(e.entry_date for e in events_) + window,
        state__in=["expected", "received"],
        obligation__state="active",
        obligation__owner_module__isnull=True,
    ).exists()
    for event in events_:
        if anything_open or event.kind == "reversal":
            on_entries_posted(event)


def create_match(
    occ: Occurrence,
    entry_id: uuid.UUID,
    line_id: uuid.UUID,
    amount: Decimal,
    how: str,
    reasons: list[str],
    audit: AuditActor,
    by: str = "system",
) -> ObligationMatch:
    refuse_if_owned(occ)
    line = ledger.get_line(line_id)
    if line is None or line.entry_id != entry_id:
        raise UnknownLine("That payment could not be found.")
    if amount <= 0 or amount > line.amount:
        raise Problem(
            "The matched amount must be more than zero and no more than the payment.",
            code="invalid_amount",
        )
    if allocated(line_id) + amount > line.amount:
        raise LineAlreadyAllocated("That payment is already matched to something else.")
    try:
        with transaction.atomic():
            match = ObligationMatch.objects.create(
                occurrence=occ,
                entry_id=entry_id,
                line_id=line_id,
                amount=amount,
                currency=line.currency,
                how=how,
                reasons=reasons,
                created_by=by,
            )
    except DatabaseError as exc:  # pragma: no cover - the unique-allocation trigger caught a race
        raise LineAlreadyAllocated("That payment is already matched to something else.") from exc
    now = get_clock().now()
    MatchEvent.objects.create(
        match=match, event="created", cause="owner" if how != "auto" else "auto", at=now, by=by
    )
    generation.log(occ, "match_added", {"match": str(match.id), "how": how}, by)
    _settle(occ, match)
    ae.audit(
        ae.MATCH_CREATED,
        "obligation_match",
        match.id,
        None,
        {"how": how, "occurrence": str(occ.id)},
        audit,
    )
    return match  # type: ignore[no-any-return]


def _settle(occ: Occurrence, match: ObligationMatch) -> None:
    """Excess becomes a credit; a paid occurrence stops reminders; stale proposals close."""
    total = read_model.matched_totals([occ.id]).get(occ.id, Decimal(0))
    if occ.amount is not None and total > occ.amount:
        PaymentCredit.objects.create(
            obligation=occ.obligation,
            source_match=match,
            amount=min(total - occ.amount, match.amount),
        )
    status = read_model.summaries([occ], household_today())[0]["status"]
    if status == "paid":
        reminders.cancel_occurrence(occ, "paid")
        MatchProposal.objects.filter(occurrence=occ, state="open").update(state="expired")
    line = ledger.get_line(match.line_id)
    if line is not None and allocated(match.line_id) >= line.amount:  # pragma: no branch
        MatchProposal.objects.filter(line_id=match.line_id, state="open").update(state="expired")
    from pfm.obligations.application import subscription_checks

    subscription_checks.on_match(match)


def void_match(
    match: ObligationMatch, cause: str, audit: AuditActor, by: str = "system"
) -> ObligationMatch:
    if match.state == "voided":
        return match
    match.state = "voided"
    match.save()
    MatchEvent.objects.create(match=match, event="voided", cause=cause, at=get_clock().now(), by=by)
    generation.log(match.occurrence, "match_voided", {"match": str(match.id), "cause": cause}, by)
    PaymentCredit.objects.filter(source_match=match, state__in=["open", "assigned"]).update(
        state="dismissed"
    )
    if cause != "coverage_removed":
        coverage.void_for_match(match, audit)
    reminders.schedule_occurrence(
        Occurrence.objects.select_related("obligation", "terms").get(id=match.occurrence_id)
    )
    ae.audit(
        ae.MATCH_VOIDED,
        "obligation_match",
        match.id,
        {"state": "active"},
        {"state": "voided", "cause": cause},
        audit,
    )
    return match
