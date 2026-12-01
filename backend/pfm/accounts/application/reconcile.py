"""ReconcileService: prove a balance against a statement (FR-013, FR-015, T052).

Reconciled means the statement's closing balance equals the ledger balance on its end date and
every posted line in the period is marked. Otherwise the answer is the difference and where to
look. Reconciling adds a Verified status to each marked entry; nothing posted is ever edited.
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from typing import Any

from django.db import transaction

from pfm.accounts.application import balances, statements
from pfm.accounts.application.errors import OwnerOnly
from pfm.accounts.domain import reconciliation as rules
from pfm.accounts.infrastructure.models import ClearedMark, FinancialAccount, Statement
from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.money import Money
from pfm.common.problems import Conflict, Problem
from pfm.identity.application.membership import Actor
from pfm.ledger.application import accounts_port, opening, transactions
from pfm.ledger.application.posting import PostingContext


class NotBalanced(Conflict):
    code = "not_balanced"
    title = "The statement doesn't match the ledger yet"


@dataclass(frozen=True)
class MissingEntry:
    kind: str  # expense | income
    date: dt.date
    description: str
    amount: Money
    category_id: uuid.UUID | None = None


def _facts(line: accounts_port.PostedLine) -> rules.LineFacts:
    return rules.LineFacts(
        line.line_id, line.entry_id, line.entry_date, line.amount, line.description
    )


def _nearby(account: FinancialAccount, statement: Statement) -> list[accounts_port.PostedLine]:
    window = dt.timedelta(days=rules.BOUNDARY_DAYS)
    before = accounts_port.lines_in_range(
        account.ledger_account_id,
        statement.period_start - window,
        statement.period_start - dt.timedelta(days=1),
    )
    after = accounts_port.lines_in_range(
        account.ledger_account_id,
        statement.period_end + dt.timedelta(days=1),
        statement.period_end + window,
    )
    return [*before, *after]


def compute_summary(
    account: FinancialAccount, statement: Statement
) -> tuple[rules.Summary, list[accounts_port.PostedLine]]:
    inside = accounts_port.lines_in_range(
        account.ledger_account_id, statement.period_start, statement.period_end
    )
    ledger = accounts_port.balances([account.ledger_account_id], statement.period_end)[
        account.ledger_account_id
    ]
    marked = set(
        ClearedMark.objects.filter(statement=statement).values_list("journal_line_id", flat=True)
    )
    summary = rules.summarise(
        closing=Money(statement.closing_balance, statement.currency),
        ledger_balance=ledger,
        lines_in_period=[_facts(line) for line in inside],
        nearby_outside=[_facts(line) for line in _nearby(account, statement)],
        marked=marked,
        start=statement.period_start,
        end=statement.period_end,
    )
    return summary, inside


def summary_json(summary: rules.Summary, cleared_total: Money) -> dict[str, Any]:
    return {
        "ledger_balance_at_end": balances.money_json(summary.ledger_balance),
        "difference": balances.money_json(summary.difference),
        "cleared_total": balances.money_json(cleared_total),
        "marked_count": summary.marked_count,
        "unmarked_count": summary.unmarked_count,
        "can_reconcile": summary.can_reconcile,
        "likely_causes": [
            {"journal_line_id": str(c.line_id), "reason": c.reason} for c in summary.likely_causes
        ],
    }


def summary_for(account: FinancialAccount, statement: Statement) -> dict[str, Any]:
    summary, inside = compute_summary(account, statement)
    marked = set(
        ClearedMark.objects.filter(statement=statement).values_list("journal_line_id", flat=True)
    )
    cleared = sum((line.amount.amount for line in inside if line.line_id in marked), 0)
    return summary_json(summary, Money(cleared, statement.currency))


def lines_for(account: FinancialAccount, statement: Statement) -> list[dict[str, Any]]:
    """The period's lines and the lines just outside it, each with its mark."""
    inside = accounts_port.lines_in_range(
        account.ledger_account_id, statement.period_start, statement.period_end
    )
    around = _nearby(account, statement)
    marks = {m.journal_line_id: m for m in ClearedMark.objects.filter(statement=statement)}
    elsewhere = {
        m.journal_line_id: m.statement_id
        for m in ClearedMark.objects.filter(
            journal_line_id__in=[line.line_id for line in [*inside, *around]]
        )
        .exclude(statement=statement)
        .exclude(statement__state=rules.SUPERSEDED)
    }
    rows = []
    for line, is_inside in [*((x, True) for x in inside), *((x, False) for x in around)]:
        mark = marks.get(line.line_id)
        rows.append(
            {
                "journal_line_id": str(line.line_id),
                "entry_id": str(line.entry_id),
                "entry_date": line.entry_date.isoformat(),
                "description": line.description,
                "amount": balances.money_json(line.amount),
                "direction": "in" if line.side == "D" else "out",
                "in_period": is_inside,
                "mark": mark.kind if mark else None,
                "mark_reason": mark.reason if mark else None,
                "cleared_on_statement_id": str(elsewhere[line.line_id])
                if line.line_id in elsewhere
                else None,
            }
        )
    return sorted(rows, key=lambda r: (r["entry_date"], r["journal_line_id"]))


@transaction.atomic
def reconcile(
    actor: Actor,
    audit: AuditActor,
    ctx: PostingContext,
    statement: Statement,
    account: FinancialAccount,
    *,
    post_opening_balance: bool = False,
) -> Statement:
    if not actor.is_owner:
        raise OwnerOnly("Ask the household owner to reconcile accounts.")
    try:
        new_state = rules.next_state("reconcile", statement.state)
    except rules.StatementRuleError as exc:
        raise statements.StatementReconciled(str(exc)) from exc
    opened = False
    if post_opening_balance:
        opened = _post_opening_from_statement(actor, audit, ctx, statement, account)
    summary, inside = compute_summary(account, statement)
    if not summary.can_reconcile:
        refusal = NotBalanced(
            f"The statement says "
            f"{Money(statement.closing_balance, statement.currency).display()} but "
            f"the ledger says {summary.ledger_balance.display()}: a difference of "
            f"{Money(abs(summary.difference.amount), statement.currency).display()}"
            + (
                f", with {summary.unmarked_count} entries not ticked."
                if summary.unmarked_count
                else "."
            ),
            summary=summary_json(summary, Money(0, statement.currency)),
        )
        raise refusal
    marked_entries = {
        line.entry_id
        for line in inside
        if ClearedMark.objects.filter(statement=statement, journal_line_id=line.line_id).exists()
    }
    accounts_port.mark_verified(
        marked_entries,
        "statement line",
        {
            "statement_id": str(statement.id),
            "document_id": str(statement.document_id) if statement.document_id else None,
        },
        audit.actor_id,
    )
    statement.state = new_state
    statement.save()
    if not account.opening_balance_known:
        account.opening_balance_known = True  # a reconciled first statement establishes the balance
        account.save()
    statements.add_event(statement, "reconciled", audit, difference=summary.difference)
    record_audit(
        audit,
        "reconcile",
        "statement",
        statement.id,
        after={"entries_verified": len(marked_entries), "opening_balance_posted": opened},
    )
    return statement


def _post_opening_from_statement(
    actor: Actor,
    audit: AuditActor,
    ctx: PostingContext,
    statement: Statement,
    account: FinancialAccount,
) -> bool:
    """For the first statement of an account with an unknown opening balance, post the statement's
    opening balance on its first day, and tick it (it is a line in the period)."""
    if account.opening_balance_known:
        raise Conflict("This account already has its opening balance.")
    earlier = Statement.objects.filter(
        account=account, period_start__lt=statement.period_start
    ).exclude(state=rules.SUPERSEDED)
    if earlier.exists():
        raise Conflict("Only the account's first statement can set its opening balance.")
    amount = Money(statement.opening_balance, statement.currency)
    if amount.amount < 0:
        raise Problem("An opening balance can't be negative.")
    if amount.amount > 0:
        entry = opening.set_opening_balance(
            account.ledger_account_id,
            statement.period_start,
            amount,
            actor,
            PostingContext(
                actor=ctx.actor,
                source_type="document",
                source_ref_extra={"statement_id": str(statement.id)},
            ),
        )
        line = next(
            ln
            for ln in accounts_port.lines_in_range(
                account.ledger_account_id, statement.period_start, statement.period_start
            )
            if ln.entry_id == entry.id
        )
        ClearedMark.objects.create(
            statement=statement,
            journal_line_id=line.line_id,
            kind="cleared",
            created_by=audit.actor_id,
        )
    account.opening_balance_known = True
    account.save()
    record_audit(
        audit,
        "opening_balance",
        "financial_account",
        account.id,
        after={"from_statement": str(statement.id), "amount": amount.as_string()},
    )
    return True


@transaction.atomic
def unreconcile(actor: Actor, audit: AuditActor, statement: Statement, reason: str) -> Statement:
    if not actor.is_owner:
        raise OwnerOnly("Ask the household owner to reconcile accounts.")
    if len(reason.strip()) < 3:
        raise Problem("Say why you are reopening this statement.")
    try:
        statement.state = rules.next_state("unreconcile", statement.state)
    except rules.StatementRuleError as exc:
        raise Conflict(str(exc)) from exc
    statement.save()
    statements.add_event(statement, "unreconciled", audit, reason=reason.strip())
    record_audit(audit, "unreconcile", "statement", statement.id, after={"reason": reason.strip()})
    return statement


@transaction.atomic
def post_missing_entry(
    actor: Actor,
    audit: AuditActor,
    statement: Statement,
    account: FinancialAccount,
    entry: MissingEntry,
) -> Statement:
    """Post an entry found on the statement but not in the ledger, with the statement as its source,
    and tick it when it falls inside the period (FR-015)."""
    from pfm.accounts.application import clearing

    if not actor.is_owner:
        raise OwnerOnly("Ask the household owner to reconcile accounts.")
    if statement.state == rules.SUPERSEDED:
        raise statements.StatementReconciled("This statement was replaced.")
    if statement.state == rules.RECONCILED:
        raise statements.StatementReconciled("This statement is reconciled. Unreconcile it first.")
    if entry.kind not in ("expense", "income"):
        raise Problem("A missing entry is money out (expense) or money in (income).")
    ledger = account.ledger_account_id
    request = transactions.TransactionRequest(
        kind=entry.kind,
        date=entry.date,
        description=entry.description,
        amount=entry.amount,
        from_account_id=ledger if entry.kind == "expense" else None,
        to_account_id=ledger if entry.kind == "income" else None,
        category_id=entry.category_id,
    )
    ctx = PostingContext(
        actor=audit,
        source_type="document",
        relocate_locked=True,
        source_ref_extra={
            "statement_id": str(statement.id),
            "document_id": str(statement.document_id) if statement.document_id else None,
        },
    )
    posted = transactions.record(request, actor, ctx)
    mine = [
        ln
        for ln in accounts_port.lines_in_range(ledger, posted.entry_date, posted.entry_date)
        if ln.entry_id == posted.id
    ]
    cleared = False
    if mine and rules.in_period(posted.entry_date, statement.period_start, statement.period_end):
        clearing.apply(
            actor, audit, statement, account, [clearing.MarkItem(mine[0].line_id, "cleared")]
        )
        cleared = True
    record_audit(
        audit,
        "missing_entry",
        "statement",
        statement.id,
        after={
            "entry_id": str(posted.id),
            "cleared": cleared,
            "date": posted.entry_date.isoformat(),
        },
    )
    return statement
