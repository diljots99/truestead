"""ClearingService: tick ledger lines as appearing on a statement (FR-012, T051).

Up to 500 lines are changed in one transaction; one audit record is written per line. A line must
be a posted line on the statement's account, dated inside the period, and cleared on at most one
live statement.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from django.db import DatabaseError, transaction

from pfm.accounts.application import statements
from pfm.accounts.application.errors import OwnerOnly
from pfm.accounts.domain import reconciliation as rules
from pfm.accounts.infrastructure.models import ClearedMark, FinancialAccount, Statement
from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.problems import Conflict, Problem
from pfm.identity.application.membership import Actor
from pfm.ledger.application import accounts_port

MAX_ITEMS = 500


class LineOutsidePeriod(Problem):
    code = "line_outside_period"
    title = "That entry is outside the statement's period"


class LineNotOnAccount(Problem):
    code = "line_not_on_account"
    title = "That entry isn't on this account"


class LineAlreadyCleared(Conflict):
    code = "line_already_cleared"
    title = "That entry is already cleared on another statement"


@dataclass(frozen=True)
class MarkItem:
    line_id: uuid.UUID
    mark: str  # cleared | explained | none
    reason: str | None = None


def _date_text(day: dt.date) -> str:
    return day.strftime("%d %b %Y").lstrip("0")


@transaction.atomic
def apply(
    actor: Actor,
    audit: AuditActor,
    statement: Statement,
    account: FinancialAccount,
    items: Sequence[MarkItem],
) -> int:
    """Mark, explain or unmark lines. Returns how many lines changed."""
    if not actor.is_owner:
        raise OwnerOnly("Ask the household owner to reconcile accounts.")
    if not 1 <= len(items) <= MAX_ITEMS:
        raise Problem(f"Send between 1 and {MAX_ITEMS} lines at a time.")
    if statement.state == rules.SUPERSEDED:
        raise statements.StatementReconciled(
            "This statement was replaced, so its marks can't change."
        )
    lines = accounts_port.posted_lines_by_ids([i.line_id for i in items])
    marks = {
        m.journal_line_id: m
        for m in ClearedMark.objects.filter(
            statement=statement, journal_line_id__in=[i.line_id for i in items]
        )
    }
    changed = 0
    for number, item in enumerate(items, start=1):
        try:
            changed += _apply_one(audit, statement, account, lines, marks, item)
        except Problem as problem:
            if len(items) > 1:
                problem.detail = (
                    f"Line {number} of {len(items)}: {problem.detail} Nothing was changed."
                )
            raise
    return changed


def _apply_one(
    audit: AuditActor,
    statement: Statement,
    account: FinancialAccount,
    lines: dict[uuid.UUID, accounts_port.PostedLine],
    marks: dict[uuid.UUID, ClearedMark],
    item: MarkItem,
) -> int:
    existing = marks.get(item.line_id)
    if item.mark == "none":
        if existing is None:
            return 0
        if statement.state == rules.RECONCILED:
            raise statements.StatementReconciled(
                "This statement is reconciled. Unreconcile it before changing its marks."
            )
        existing.delete()
        del marks[item.line_id]
        record_audit(
            audit, "unmark", "journal_line", item.line_id, after={"statement_id": str(statement.id)}
        )
        return 1
    line = lines.get(item.line_id)
    if line is None or line.ledger_account_id != account.ledger_account_id:
        raise LineNotOnAccount("That entry isn't a recorded entry on this account.")
    if not rules.in_period(line.entry_date, statement.period_start, statement.period_end):
        raise LineOutsidePeriod(
            f"That entry is dated {_date_text(line.entry_date)}, but this statement covers "
            f"{_date_text(statement.period_start)} to {_date_text(statement.period_end)}.",
            entry_date=line.entry_date.isoformat(),
        )
    if item.mark == "explained" and not (item.reason or "").strip():
        raise Problem("Say why this entry is explained, for example “reversed pair”.")
    kind = ClearedMark.Kind.EXPLAINED if item.mark == "explained" else ClearedMark.Kind.CLEARED
    reason = (item.reason or "").strip() or None
    if existing is not None and existing.kind == kind and existing.reason == reason:
        return 0
    if statement.state == rules.RECONCILED:
        raise statements.StatementReconciled(
            "This statement is reconciled. Unreconcile it before changing its marks."
        )
    if existing is not None:
        existing.kind, existing.reason = kind, reason
        existing.save()
    else:
        try:
            with transaction.atomic():
                marks[item.line_id] = ClearedMark.objects.create(
                    statement=statement,
                    journal_line_id=item.line_id,
                    kind=kind,
                    reason=reason,
                    created_by=audit.actor_id,
                )
        except DatabaseError as exc:
            if "line_already_cleared" in str(exc):
                raise LineAlreadyCleared(
                    "That entry is already cleared on another statement of this account."
                ) from exc
            raise
    record_audit(
        audit,
        "mark",
        "journal_line",
        item.line_id,
        after={"statement_id": str(statement.id), "kind": kind, "reason": reason},
    )
    return 1
