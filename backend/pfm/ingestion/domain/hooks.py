"""Reviewed hooks for built-in readers (FR-009a): small, pure, deterministic.

A hook runs after the engine has read a layout and may only fill in what the statement does not
print. It never changes a line's amount, date or direction.
"""

from __future__ import annotations

from typing import Any

from pfm.ingestion.domain.engine import Extraction, register_hook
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


def register_all() -> None:
    register_hook("chain_balances", chain_balances)
