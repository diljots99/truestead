"""Reviewed hooks for built-in readers (FR-009a): small, pure, deterministic.

A hook runs after the engine has read a layout and may only fill in what the statement does not
print. It never changes a line's amount, date or direction.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from pfm.ingestion.domain.engine import Extraction, ParsedLine, register_hook
from pfm.ingestion.domain.layout import Layout


def chain_balances(definition: dict[str, Any], layout: Layout, out: Extraction) -> None:
    """Statements that show a running balance but no opening or closing figure.

    The closing balance is the last line's balance; the opening balance is the first line's
    balance taken back by that line. Every other line is still checked against the running
    balance by the gate, so one wrong line cannot hide (FR-010).
    """
    if not out.lines or any(
        ln.balance is None or ln.direction is None or ln.amount is None for ln in out.lines
    ):
        return
    first, last = out.lines[0], out.lines[-1]
    assert first.balance is not None and first.amount is not None and last.balance is not None
    if out.fields.get("closing_balance") is None:
        out.fields["closing_balance"] = last.balance
    if out.fields.get("opening_balance") is None:
        step = first.amount if first.direction == "credit" else -first.amount
        out.fields["opening_balance"] = first.balance - step


def period_from_lines(definition: dict[str, Any], layout: Layout, out: Extraction) -> None:
    """Statements that do not print their period: it runs from the first line to the last."""
    days = sorted(ln.date for ln in out.lines if ln.date is not None)
    if not days:
        return
    if out.fields.get("period_start") is None:
        out.fields["period_start"] = days[0]
    if out.fields.get("period_end") is None:
        out.fields["period_end"] = days[-1]


HALF_RUPEE = Decimal("0.50")


def rupee_rounding(definition: dict[str, Any], layout: Layout, out: Extraction) -> None:
    """Cards whose printed amount due is rounded to the whole rupee.

    When the lines add up to the amount due within half a rupee, the difference is the bank's
    rounding. It is added as its own line, so the card's balance in the books follows the
    statement exactly; any bigger difference is left for the gate to reject.
    """
    previous, due = out.fields.get("previous_balance"), out.fields.get("total_amount_due")
    if previous is None or due is None or any(ln.amount is None for ln in out.lines):
        return
    computed = previous
    for ln in out.lines:
        assert ln.amount is not None
        computed += ln.amount if ln.direction == "debit" else -ln.amount
    gap = due - computed
    if gap == 0 or abs(gap) > HALF_RUPEE:
        return
    out.lines.append(
        ParsedLine(
            ordinal=len(out.lines) + 1,
            date=out.fields.get("period_end"),
            date_ambiguous=False,
            narration="Rounding to the whole rupee",
            amount=abs(gap),
            direction="debit" if gap > 0 else "credit",
        )
    )


def register_all() -> None:
    register_hook("rupee_rounding", rupee_rounding)
    register_hook("chain_balances", chain_balances)
    register_hook("period_from_lines", period_from_lines)
