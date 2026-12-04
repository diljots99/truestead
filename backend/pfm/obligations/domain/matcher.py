"""Matching a posted payment line to an occurrence (FR-005, FR-006, research R5).

Pure and explainable. A fixed amount must match exactly; a variable one within the larger of 1%
or 10 rupees. The line must fall within 15 days of the due date and the payee must match. A
partial or larger payment is never matched automatically: it becomes a proposal the owner
decides on. Each result carries the reasons shown to the owner.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass
from decimal import Decimal

WINDOW_DAYS = 15
MIN_TOLERANCE = Decimal(10)
PERCENT = Decimal("0.01")
_WORDS = re.compile(r"[a-z0-9]+")
STOP = {"payment", "pay", "bill", "to", "for", "the", "of", "upi", "neft", "imps", "and", "ltd"}


@dataclass(frozen=True)
class OccurrenceFacts:
    occurrence_id: str
    due_date: dt.date
    amount: Decimal | None
    amount_is_fixed: bool
    payee_label: str
    payee_counterparty: str | None
    paying_ledger_account: str | None = None


@dataclass(frozen=True)
class LineFacts:
    line_id: str
    entry_id: str
    entry_date: dt.date
    amount: Decimal
    text: str  # description and memo together
    ledger_account: str | None = None


@dataclass(frozen=True)
class Candidate:
    occurrence_id: str
    line_id: str
    entry_id: str
    amount: Decimal  # the portion proposed
    exact: bool  # within tolerance: eligible for automatic matching
    score: Decimal
    reasons: list[str]


def tolerance(amount: Decimal, fixed: bool) -> Decimal:
    return Decimal(0) if fixed else max(amount * PERCENT, MIN_TOLERANCE)


def _tokens(text: str) -> set[str]:
    return {t for t in _WORDS.findall(text.lower()) if t not in STOP and len(t) > 1}


def payee_matches(o: OccurrenceFacts, line_text: str) -> bool:
    wanted = _tokens(o.payee_counterparty or "") | _tokens(o.payee_label)
    if not wanted:
        return False
    return len(wanted & _tokens(line_text)) >= max(1, min(2, len(_tokens(o.payee_label)) or 1))


def evaluate(o: OccurrenceFacts, line: LineFacts) -> Candidate | None:
    delta = abs((line.entry_date - o.due_date).days)
    if delta > WINDOW_DAYS or not payee_matches(o, line.text):
        return None
    reasons = [f"Payee matches {o.payee_label}", f"Paid {delta} days from the due date"]
    closeness = Decimal(1) - Decimal(delta) / Decimal(WINDOW_DAYS + 1)
    if o.amount is None:
        exact, amount = False, line.amount  # nothing known to compare: owner decides
        reasons.append("The bill amount was not known")
        points = Decimal("0.5")
    else:
        diff = line.amount - o.amount
        if abs(diff) <= tolerance(o.amount, o.amount_is_fixed):
            exact, amount = True, min(line.amount, o.amount) if diff > 0 else line.amount
            reasons.append("Amount matches")
            points = Decimal("0.5")
        elif diff < 0:
            exact, amount, points = False, line.amount, Decimal("0.2")
            reasons.append("Less than the amount due: a partial payment")
        else:
            exact, amount, points = False, line.amount, Decimal("0.2")
            reasons.append("More than the amount due: the extra becomes a credit")
    return Candidate(
        o.occurrence_id,
        line.line_id,
        line.entry_id,
        amount,
        exact,
        Decimal("0.35") + points + Decimal("0.15") * closeness,
        reasons,
    )
