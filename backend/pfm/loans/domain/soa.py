"""Statement of account: the gate and the row matcher (research R10, R11). Pure Python."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal


@dataclass(frozen=True)
class SoaRowFact:
    row_no: int
    row_date: dt.date
    kind: str  # emi, disbursal, charge, rate_change, capitalisation, adjustment, interest_only
    principal: Decimal = Decimal(0)
    interest: Decimal = Decimal(0)
    charges: Decimal = Decimal(0)
    total: Decimal = Decimal(0)
    reference: str | None = None


@dataclass(frozen=True)
class GateResult:
    passed: bool
    reason: str
    expected_closing: Decimal


def gate(opening: Decimal, closing: Decimal, rows: list[SoaRowFact]) -> GateResult:
    """opening + disbursals - principal repaid + capitalised interest +/- adjustments = closing.
    Failing means nothing is imported and the document goes to review."""
    expected = opening
    for row in rows:
        if row.kind == "disbursal":
            expected += row.principal if row.principal else row.total
        elif row.kind == "capitalisation":
            expected += row.interest if row.interest else row.total
        elif row.kind == "adjustment":
            expected += row.principal  # signed: a credit adjustment is negative
        elif row.kind in ("emi", "interest_only"):
            expected -= row.principal
    if expected == closing:
        return GateResult(True, "The statement adds up.", expected)
    gap = closing - expected
    return GateResult(
        False,
        f"The statement doesn't add up: opening and rows give {expected}, but it says {closing} "
        f"(difference {gap}).",
        expected,
    )


@dataclass(frozen=True)
class Candidate:
    entry_id: str
    entry_date: dt.date
    amount: Decimal
    reference: str | None = None
    taken: bool = False


@dataclass(frozen=True)
class MatchProposal:
    row_no: int
    entry_id: str | None
    reasons: list[str] = field(default_factory=list)
    difference: str | None = None  # none, principal, interest, charges, missing_entry


def propose_matches(
    rows: list[SoaRowFact], candidates: list[Candidate], window_days: int
) -> list[MatchProposal]:
    """Match each money row to one platform entry by reference, else by date window and amount.
    A row with nothing near it is `missing_entry`, raised to the owner."""
    used: set[str] = set()
    proposals: list[MatchProposal] = []
    for row in rows:
        if row.kind in ("rate_change", "adjustment"):
            continue
        want = row.total or (row.principal + row.interest + row.charges)
        found: Candidate | None = None
        reasons: list[str] = []
        for candidate in candidates:
            if candidate.entry_id in used or candidate.taken:
                continue
            if row.reference and candidate.reference == row.reference:
                found, reasons = candidate, ["reference matches"]
                break
        if found is None:
            near = [
                c
                for c in candidates
                if c.entry_id not in used
                and not c.taken
                and abs((c.entry_date - row.row_date).days) <= window_days
                and c.amount == want
            ]
            if near:
                found = min(near, key=lambda c: abs((c.entry_date - row.row_date).days))
                reasons = [f"amount {want} matches", "date is inside the window"]
        if found is None:
            proposals.append(
                MatchProposal(row.row_no, None, ["nothing close enough"], "missing_entry")
            )
        else:
            used.add(found.entry_id)
            proposals.append(MatchProposal(row.row_no, found.entry_id, reasons, None))
    return proposals


def likely_causes(difference: Decimal, rate_flag: bool, has_unmatched: bool) -> list[str]:
    """Plain-words suggestions when the closing principal differs from the ledger (R11)."""
    causes: list[str] = []
    if has_unmatched:
        causes.append("A payment on the statement isn't recorded here yet.")
    if rate_flag:
        causes.append("The interest rate may have changed without being recorded.")
    if difference != 0:
        causes.append("An EMI may have been split into the wrong principal and interest.")
    return causes
