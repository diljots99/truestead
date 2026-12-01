"""Reconciliation rules (pure; F02 research R6).

A statement is reconciled only when its closing balance equals the ledger balance on its end date
and every posted line in its period is marked. Anything else shows the difference and the likely
causes. Balances use the account's natural sign: positive means money held for an asset account
and money owed for a card.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from decimal import Decimal

from pfm.common.money import Money

BOUNDARY_DAYS = 3

RECEIVED, RECONCILED, BROKEN, SUPERSEDED = "received", "reconciled", "broken", "superseded"
LIVE_STATES = (RECEIVED, RECONCILED, BROKEN)


class StatementRuleError(ValueError):
    code = "invalid_statement"


@dataclass(frozen=True)
class LineFacts:
    line_id: uuid.UUID
    entry_id: uuid.UUID
    entry_date: dt.date
    amount: Money
    description: str = ""


@dataclass(frozen=True)
class LikelyCause:
    line_id: uuid.UUID
    # unmarked_in_period | near_start_boundary | near_end_boundary | amount_equals_difference
    reason: str


@dataclass(frozen=True)
class Summary:
    ledger_balance: Money
    difference: Money  # ledger balance minus the statement's closing balance
    marked_count: int
    unmarked_count: int
    can_reconcile: bool
    likely_causes: tuple[LikelyCause, ...]


def in_period(day: dt.date, start: dt.date, end: dt.date) -> bool:
    return start <= day <= end


def chain_gap(previous_closing: Money | None, opening: Money) -> Money | None:
    """Opening minus the previous statement's closing, or None when they agree (FR-014)."""
    if previous_closing is None or previous_closing.currency != opening.currency:
        return None
    gap = opening.amount - previous_closing.amount
    return Money(gap, opening.currency) if gap != 0 else None


def date_gap_days(previous_end: dt.date | None, start: dt.date) -> int | None:
    """Days with no statement between the previous one and this one (None when none are missing)."""
    if previous_end is None:
        return None
    missing = (start - previous_end).days - 1
    return missing if missing > 0 else None


def validate_period(start: dt.date, end: dt.date, today: dt.date) -> None:
    if end < start:
        raise StatementRuleError("The statement can't end before it starts.")
    if end > today:
        raise StatementRuleError("A statement can't end in the future.")


def likely_causes(
    lines_in_period: Sequence[LineFacts],
    nearby_outside: Sequence[LineFacts],
    marked: Collection[uuid.UUID],
    difference: Money,
    start: dt.date,
    end: dt.date,
) -> tuple[LikelyCause, ...]:
    """Where to look when the difference isn't zero: unmarked lines, lines just outside either end
    (perhaps dated on the wrong side), and any line equal to the difference."""
    found: list[LikelyCause] = []
    wanted = abs(difference.amount)
    window = dt.timedelta(days=BOUNDARY_DAYS)
    for line in lines_in_period:
        if line.line_id not in marked:
            found.append(LikelyCause(line.line_id, "unmarked_in_period"))
        if line.entry_date - start <= window and line.line_id not in marked:
            found.append(LikelyCause(line.line_id, "near_start_boundary"))
        if end - line.entry_date <= window and line.line_id not in marked:
            found.append(LikelyCause(line.line_id, "near_end_boundary"))
    for line in nearby_outside:
        reason = "near_start_boundary" if line.entry_date < start else "near_end_boundary"
        found.append(LikelyCause(line.line_id, reason))
    if wanted != 0:
        for line in [*lines_in_period, *nearby_outside]:
            if line.amount.amount == wanted:
                found.append(LikelyCause(line.line_id, "amount_equals_difference"))
    return tuple(found)


def summarise(
    *,
    closing: Money,
    ledger_balance: Money,
    lines_in_period: Sequence[LineFacts],
    nearby_outside: Sequence[LineFacts],
    marked: Collection[uuid.UUID],
    start: dt.date,
    end: dt.date,
) -> Summary:
    """The reconciliation picture: the difference, what is marked, and if it can be reconciled."""
    difference = Money(ledger_balance.amount - closing.amount, closing.currency)
    in_marks = [line for line in lines_in_period if line.line_id in marked]
    unmarked = len(lines_in_period) - len(in_marks)
    balanced = difference.amount == Decimal(0)
    causes = (
        ()
        if balanced and unmarked == 0
        else likely_causes(lines_in_period, nearby_outside, marked, difference, start, end)
    )
    return Summary(
        ledger_balance, difference, len(in_marks), unmarked, balanced and unmarked == 0, causes
    )


_TRANSITIONS = {
    ("reconcile", RECEIVED): RECONCILED,
    ("reconcile", BROKEN): RECONCILED,
    ("unreconcile", RECONCILED): RECEIVED,
    ("break", RECONCILED): BROKEN,
    ("supersede", RECEIVED): SUPERSEDED,
    ("supersede", RECONCILED): SUPERSEDED,
    ("supersede", BROKEN): SUPERSEDED,
}


def next_state(action: str, state: str) -> str:
    """The state after an action, or an error in plain words when it isn't allowed."""
    try:
        return _TRANSITIONS[(action, state)]
    except KeyError:
        raise StatementRuleError(
            f"A {state} statement can't be {action.replace('_', ' ')}d."
        ) from None


def statements_broken_by(rows: Sequence[tuple[dt.date, dt.date, str]], posted: dt.date) -> set[int]:
    """Which statements a posting dated `posted` breaks: every reconciled one whose period ends
    on or after that date, since the posting changes the ledger balance on each end date."""
    return {
        index
        for index, (_start, end, state) in enumerate(rows)
        if state == RECONCILED and end >= posted
    }
