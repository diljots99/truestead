"""The statement summary identity and the comparison with posted lines (R3, FR-002, FR-003).

Exact `Decimal` equality: a difference of one paisa is a failure. Pure Python, no Django.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

KINDS = ("purchases", "fees", "taxes", "interest", "payments_credits", "emis_billed")


@dataclass(frozen=True)
class Figures:
    opening: Decimal
    purchases: Decimal
    emis_billed: Decimal
    interest: Decimal
    fees: Decimal
    taxes: Decimal
    payments_credits: Decimal
    total_due: Decimal


@dataclass(frozen=True)
class IdentityFailure:
    computed_total: Decimal
    difference: Decimal  # printed total minus computed total


@dataclass(frozen=True)
class LineMismatch:
    kind: str
    summary_amount: Decimal
    lines_amount: Decimal


def computed_total(f: Figures) -> Decimal:
    return (
        f.opening
        + f.purchases
        + f.emis_billed
        + f.interest
        + f.fees
        + f.taxes
        - (f.payments_credits)
    )


def check_identity(f: Figures) -> IdentityFailure | None:
    """None when the printed figures add up to the printed total, else the failure."""
    total = computed_total(f)
    if total == f.total_due:
        return None
    return IdentityFailure(total, f.total_due - total)


def compare_lines(summary: dict[str, Decimal], lines: dict[str, Decimal]) -> list[LineMismatch]:
    """One mismatch per kind the caller could total from posted lines and that differs from the
    summary. A kind missing from `lines` was not compared (never reported as a mismatch)."""
    return [
        LineMismatch(kind, summary[kind], lines[kind])
        for kind in KINDS
        if kind in lines and kind in summary and summary[kind] != lines[kind]
    ]
