"""StatementService: record statements, attach their files, and read them (T050).

A statement is accepted even when its opening balance doesn't match the previous closing or days
are missing: those are flagged, not refused (FR-014). An overlapping period is refused with the
conflicting statement named, unless the new statement supersedes it.
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from typing import Any

from django.db import DatabaseError, transaction

from pfm.accounts.application import accounts, balances, holdings
from pfm.accounts.application.errors import OwnerOnly
from pfm.accounts.domain import reconciliation as rules
from pfm.accounts.infrastructure.models import FinancialAccount, Statement, StatementEvent
from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.clock import get_clock
from pfm.common.money import Money
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.documents.application import links as document_links
from pfm.documents.application import services as documents
from pfm.identity.application.membership import Actor

LIVE = list(rules.LIVE_STATES)


class StatementOverlap(Conflict):
    code = "statement_overlap"
    title = "That period overlaps another statement"


class StatementReconciled(Conflict):
    code = "statement_reconciled"
    title = "This statement is reconciled"


@dataclass(frozen=True)
class StatementInput:
    account_id: uuid.UUID
    period_start: dt.date
    period_end: dt.date
    opening_balance: Money
    closing_balance: Money
    document_id: uuid.UUID | None = None
    supersedes_id: uuid.UUID | None = None


def add_event(
    statement: Statement,
    action: str,
    audit: AuditActor,
    *,
    cause_entry_id: uuid.UUID | None = None,
    difference: Money | None = None,
    reason: str | None = None,
) -> StatementEvent:
    event: StatementEvent = StatementEvent.objects.create(
        statement=statement,
        action=action,
        cause_entry_id=cause_entry_id,
        difference=difference.amount if difference is not None else None,
        reason=reason,
        recorded_at=get_clock().now(),
        recorded_by=audit.actor_id,
    )
    return event


def get_statement(actor: Actor, statement_id: uuid.UUID) -> tuple[Statement, FinancialAccount]:
    statement: Statement | None = (
        Statement.objects.select_related("account").filter(id=statement_id).first()
    )
    if statement is None:
        raise NotVisible("No such statement.")
    account = accounts.get_account(actor, statement.account_id)  # also checks the caller may see it
    return statement, account


def _previous(account_id: uuid.UUID, start: dt.date, exclude: uuid.UUID | None) -> Statement | None:
    qs = Statement.objects.filter(account_id=account_id, state__in=LIVE, period_end__lt=start)
    if exclude:
        qs = qs.exclude(id=exclude)
    previous: Statement | None = qs.order_by("-period_end").first()
    return previous


def _overlapping(account_id: uuid.UUID, start: dt.date, end: dt.date) -> Statement | None:
    overlapping: Statement | None = (
        Statement.objects.filter(
            account_id=account_id, state__in=LIVE, period_start__lte=end, period_end__gte=start
        )
        .order_by("period_start")
        .first()
    )
    return overlapping


def _overlap_problem(other: Statement) -> StatementOverlap:
    return StatementOverlap(
        f"That period overlaps the statement for {other.period_start.isoformat()} to "
        f"{other.period_end.isoformat()}. If the new one replaces it, say so and the old one is "
        "kept as superseded.",
        conflicting_statement_id=str(other.id),
    )


@transaction.atomic
def create(actor: Actor, audit: AuditActor, data: StatementInput) -> Statement:
    if not actor.is_owner:
        raise OwnerOnly("Ask the household owner to record statements.")
    account = accounts.get_account(actor, data.account_id)
    try:
        rules.validate_period(data.period_start, data.period_end, holdings.today())
    except rules.StatementRuleError as exc:
        raise Problem(str(exc)) from exc
    for money in (data.opening_balance, data.closing_balance):
        if money.currency != account.currency:
            raise Problem(
                f"Statement balances must be in {account.currency}, the account's currency."
            )
    if (
        data.document_id is not None
        and not documents.Document.objects.filter(id=data.document_id).exists()
    ):
        raise Problem("That file isn't in your documents.")

    old: Statement | None = None
    if data.supersedes_id is not None:
        old = Statement.objects.filter(id=data.supersedes_id, account_id=account.id).first()
        if old is None or old.state == rules.SUPERSEDED:
            raise Problem(
                "The statement you are replacing isn't one of this account's live statements."
            )
    clash = _overlapping(account.id, data.period_start, data.period_end)
    if clash is not None and (old is None or clash.id != old.id):
        raise _overlap_problem(clash)
    if old is not None:
        old.state = rules.next_state("supersede", old.state)
        old.save()

    before = _previous(account.id, data.period_start, None)
    gap = rules.chain_gap(
        Money(before.closing_balance, before.currency) if before else None, data.opening_balance
    )
    try:
        statement: Statement = Statement.objects.create(
            account=account,
            period_start=data.period_start,
            period_end=data.period_end,
            opening_balance=data.opening_balance.amount,
            closing_balance=data.closing_balance.amount,
            currency=account.currency,
            document_id=data.document_id,
            supersedes=old,
            chain_gap_amount=gap.amount if gap else None,
            date_gap_days=rules.date_gap_days(
                before.period_end if before else None, data.period_start
            ),
            created_by=audit.actor_id,
        )
    except DatabaseError as exc:  # a concurrent insert for the same account won the race
        if "statement_overlap" in str(exc):
            raise StatementOverlap("Another statement for these dates was just recorded.") from exc
        raise
    add_event(statement, "created", audit)
    if old is not None:
        add_event(old, "superseded", audit, reason=f"replaced by {statement.id}")
        record_audit(
            audit, "supersede", "statement", old.id, after={"replaced_by": str(statement.id)}
        )
    record_audit(
        audit,
        "create",
        "statement",
        statement.id,
        after={
            "account_id": str(account.id),
            "period": [data.period_start.isoformat(), data.period_end.isoformat()],
            "closing_balance": data.closing_balance.as_string(),
            "chain_gap": gap.as_string() if gap else None,
            "date_gap_days": statement.date_gap_days,
        },
    )
    return statement


@transaction.atomic
def attach_document(
    actor: Actor, audit: AuditActor, statement: Statement, data: bytes, filename: str
) -> Statement:
    """Store the statement file unaltered and link it. Not allowed once reconciled (FR-011)."""
    if not actor.is_owner:
        raise OwnerOnly("Ask the household owner to attach statement files.")
    if statement.state == rules.RECONCILED:
        raise StatementReconciled("This statement is reconciled, so its file can't be replaced.")
    stored = documents.upload(data, filename, audit)
    before = statement.document_id
    statement.document_id = stored.document.id
    statement.save()
    # the vault's link is the evidence that the statement's figures came from this file
    document_links.link(audit, stored.document.id, "statement", statement.id, is_evidence=True)
    record_audit(
        audit,
        "attach_document",
        "statement",
        statement.id,
        before={"document_id": str(before) if before else None},
        after={"document_id": str(stored.document.id), "deduplicated": stored.deduplicated},
    )
    return statement


def list_statements(
    actor: Actor, *, account_id: uuid.UUID | None, state: str | None
) -> list[Statement]:
    visible = accounts.list_visible_account_ids(actor)
    qs = Statement.objects.filter(account_id__in=visible)
    if account_id:
        qs = qs.filter(account_id=account_id)
    if state:
        qs = qs.filter(state=state)
    return list(qs.order_by("-period_end", "-created_at"))


def statement_json(statement: Statement) -> dict[str, Any]:
    cause = None
    if statement.state == rules.BROKEN:
        last = statement.events.filter(action="broken").order_by("-recorded_at", "-id").first()
        cause = str(last.cause_entry_id) if last and last.cause_entry_id else None
    return {
        "id": str(statement.id),
        "account_id": str(statement.account_id),
        "period_start": statement.period_start.isoformat(),
        "period_end": statement.period_end.isoformat(),
        "opening_balance": balances.money_json(
            Money(statement.opening_balance, statement.currency)
        ),
        "closing_balance": balances.money_json(
            Money(statement.closing_balance, statement.currency)
        ),
        "document_id": str(statement.document_id) if statement.document_id else None,
        "state": statement.state,
        "supersedes_id": str(statement.supersedes_id) if statement.supersedes_id else None,
        "chain_gap": balances.money_json(Money(statement.chain_gap_amount, statement.currency))
        if statement.chain_gap_amount is not None
        else None,
        "date_gap_days": statement.date_gap_days,
        "broken_by_entry_id": cause,
        "source": statement.source,
    }


def events_json(statement: Statement) -> list[dict[str, Any]]:
    return [
        {
            "action": e.action,
            "cause_entry_id": str(e.cause_entry_id) if e.cause_entry_id else None,
            "reason": e.reason,
            "recorded_at": e.recorded_at.isoformat(),
        }
        for e in statement.events.order_by("recorded_at", "id")
    ]
