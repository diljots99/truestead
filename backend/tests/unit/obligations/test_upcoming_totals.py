"""T031: the Upcoming total counts known amounts only and says how many are unknown."""

from __future__ import annotations

from decimal import Decimal

from pfm.obligations.application.upcoming import totals


def row(status: str, amount: str | None, remainder: str | None = None) -> dict[str, object]:
    def money(v: str | None) -> dict[str, str] | None:
        return None if v is None else {"amount": v, "currency": "INR"}

    return {"status": status, "amount": money(amount), "remainder": money(remainder)}


def test_known_amounts_are_added_and_unknown_ones_counted() -> None:
    rows = [row("expected", "100.50"), row("overdue", "200.25"), row("expected", None)]
    assert totals(rows) == (Decimal("300.75"), 1)


def test_a_partly_paid_row_counts_only_what_is_left() -> None:
    assert totals([row("partly_paid", "1000.00", "400.00")]) == (Decimal("400.00"), 0)


def test_closed_rows_are_left_out() -> None:
    rows = [
        row("paid", "500.00"),
        row("waived", None),
        row("cancelled", "9.00"),
        row("skipped", "1"),
    ]
    assert totals(rows) == (Decimal(0), 0)


def test_nothing_to_total() -> None:
    assert totals([]) == (Decimal(0), 0)
