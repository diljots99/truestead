"""EPF and NPS contributions as income (US5, FR-014a): counted when known, Unknown when not."""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

from pfm.common.networth_contract import PayrollMonth
from pfm.networth.domain.cash_flow import ContributionAmount

COUNTED = ("epf_employee", "epf_employer", "nps_employee", "nps_employer")
ALL = (*COUNTED, "eps_employer")


def contributions_for(
    month: str, rows: Sequence[PayrollMonth] | None
) -> tuple[list[ContributionAmount], list[str]]:
    """Each kind for a month, plus the months that are Unknown because no slip or statement exists.

    `rows` is None when no module provides payroll data at all: every kind is Unknown."""
    found = next((r for r in rows or () if r.month == month), None)
    amounts = [
        ContributionAmount(
            kind,
            getattr(found, kind) if found else None,
            found.source_ref if found else "",
            counted=kind in COUNTED,
        )
        for kind in ALL
    ]
    unknown = [month] if any(c.amount is None for c in amounts if c.counted) else []
    return amounts, unknown


def total_counted(amounts: Sequence[ContributionAmount]) -> Decimal:
    return sum((c.amount for c in amounts if c.counted and c.amount is not None), Decimal(0))
