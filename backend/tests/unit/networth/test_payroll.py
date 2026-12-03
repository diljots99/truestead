"""T052: payroll contributions."""

from __future__ import annotations

from decimal import Decimal

from pfm.common.networth_contract import PayrollMonth
from pfm.networth.domain.payroll import contributions_for, total_counted

FULL = PayrollMonth(
    "2026-11",
    Decimal("6000"),
    Decimal("6000"),
    Decimal("2000"),
    Decimal("1000"),
    Decimal("1250"),
    "slip-1",
)


def test_known_month_counts_four_kinds_and_keeps_eps_apart() -> None:
    amounts, unknown = contributions_for("2026-11", [FULL])
    assert unknown == [] and total_counted(amounts) == Decimal("15000")
    eps = next(a for a in amounts if a.kind == "eps_employer")
    assert eps.amount == Decimal("1250") and not eps.counted
    assert all(a.source_ref == "slip-1" for a in amounts)


def test_missing_month_is_unknown_and_named() -> None:
    amounts, unknown = contributions_for("2026-10", [FULL])
    assert unknown == ["2026-10"] and total_counted(amounts) == 0
    assert all(a.amount is None for a in amounts)


def test_no_source_at_all_is_unknown() -> None:
    assert contributions_for("2026-11", None)[1] == ["2026-11"]


def test_a_partly_filled_month_is_unknown_for_the_missing_kinds() -> None:
    partial = PayrollMonth("2026-11", Decimal("6000"), None, None, None, None)
    amounts, unknown = contributions_for("2026-11", [partial])
    assert unknown == ["2026-11"] and total_counted(amounts) == Decimal("6000")
