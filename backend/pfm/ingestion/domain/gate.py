"""The verification gate: do the lines add up to the statement's own balances? (R6, FR-010).

Exact decimals, no tolerance, no override. A bank statement is `chain` when every line shows a
running balance, otherwise `totals`; a card statement is `card_totals`. Balances follow the
statement's own sign: held-positive for bank accounts, owed-positive for cards.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class GateLine:
    ordinal: int
    date: dt.date | None
    amount: Decimal
    direction: str  # debit | credit
    balance: Decimal | None = None


@dataclass(frozen=True)
class GateResult:
    status: str  # pass | fail
    check: str | None = None
    break_ordinal: int | None = None
    expected: Decimal | None = None
    found: Decimal | None = None
    note: str | None = None
    reason: str = ""

    @property
    def passed(self) -> bool:
        return self.status == "pass"


def effect(line: GateLine, owed_positive: bool) -> Decimal:
    """How the line moves the statement's balance."""
    raises = "debit" if owed_positive else "credit"
    return line.amount if line.direction == raises else -line.amount


def _fail(**kw: object) -> GateResult:
    return GateResult(status="fail", **kw)  # type: ignore[arg-type]


def _gap_note(lines: Sequence[GateLine], ordinal: int) -> str | None:
    """A long silence before the break suggests a missing page (FR-010)."""
    by_ord = {ln.ordinal: i for i, ln in enumerate(lines)}
    i = by_ord.get(ordinal)
    if not i:
        return None
    before, here = lines[i - 1].date, lines[i].date
    if before and here and (here - before).days > 7:
        return (
            f"no lines between {before.day} {before:%b} and {here.day} {here:%b}: "
            "possible missing page"
        )
    return None


def chain(
    opening: Decimal, closing: Decimal, lines: Sequence[GateLine], owed_positive: bool
) -> GateResult:
    running = opening
    for ln in lines:
        running += effect(ln, owed_positive)
        if ln.balance is not None and ln.balance != running:
            return _fail(
                check="chain",
                break_ordinal=ln.ordinal,
                expected=running,
                found=ln.balance,
                note=_gap_note(lines, ln.ordinal),
                reason="The running balance stops matching here.",
            )
    if running != closing:
        return _fail(
            check="chain",
            break_ordinal=lines[-1].ordinal if lines else None,
            expected=running,
            found=closing,
            reason="The lines do not add up to the closing balance.",
        )
    return GateResult(status="pass", check="chain")


def totals(
    opening: Decimal, closing: Decimal, lines: Sequence[GateLine], owed_positive: bool
) -> GateResult:
    computed = opening + sum((effect(ln, owed_positive) for ln in lines), Decimal(0))
    if computed != closing:
        return _fail(
            check="totals",
            expected=computed,
            found=closing,
            reason="Opening balance plus the lines does not equal the closing balance.",
        )
    return GateResult(status="pass", check="totals")


def card_totals(previous: Decimal, total_due: Decimal, lines: Sequence[GateLine]) -> GateResult:
    """Previous balance + purchases and charges - payments and credits = total amount due."""
    computed = previous + sum((effect(ln, True) for ln in lines), Decimal(0))
    if computed != total_due:
        return _fail(
            check="card_totals",
            expected=computed,
            found=total_due,
            reason="Previous balance plus the lines does not equal the amount due.",
        )
    return GateResult(status="pass", check="card_totals")


def run(
    *,
    statement_type: str,
    opening: Decimal | None,
    closing: Decimal | None,
    previous: Decimal | None,
    total_due: Decimal | None,
    lines: Sequence[GateLine],
) -> GateResult:
    """Choose and run the check. Anything not read makes the gate fail: unknown is never zero."""
    if statement_type == "credit_card":
        if previous is None or total_due is None:
            return _fail(
                check="card_totals", reason="The previous balance or amount due was not read."
            )
        return card_totals(previous, total_due, lines)
    if opening is None or closing is None:
        return _fail(check="totals", reason="The opening or closing balance was not read.")
    if lines and all(ln.balance is not None for ln in lines):
        return chain(opening, closing, lines, False)
    return totals(opening, closing, lines, False)


def balance_after(
    opening: Decimal, lines: Sequence[GateLine], before: dt.date, owed_positive: bool = False
) -> Decimal:
    """The running balance after the last line dated before `before` (opening if none)."""
    running = opening
    for ln in lines:
        if ln.date is not None and ln.date < before:
            running += effect(ln, owed_positive)
    return running
