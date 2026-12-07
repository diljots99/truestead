"""Month-resolved simulation of several prepayments on one loan (F13 plan Q1).

The multi-prepayment generalisation of `calculators.part_payment`: the same engine
(`amortisation.build`), the same treatment of the two options, but any number of dated
prepayments. A single prepayment on the as-of date gives exactly the figures of
`calculators.part_payment` (a parity test asserts it). Pure: no database, no clock.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass, replace
from decimal import Decimal

from pfm.loans.domain import amortisation as engine
from pfm.loans.domain.amortisation import PartPayment, Row, TermSpec

TENURE = "tenure"
EMI = "emi"


@dataclass(frozen=True)
class Prepayment:
    on: dt.date
    amount: Decimal


@dataclass(frozen=True)
class Simulation:
    rows: tuple[Row, ...]
    end_date: dt.date | None
    total_interest: Decimal
    baseline_end: dt.date | None
    baseline_interest: Decimal
    interest_saved: Decimal
    first_emi: Decimal
    new_emi: Decimal
    overpaid: Decimal  # prepaid money beyond what was owed (the loan closed early)

    @property
    def closed(self) -> bool:
        return bool(self.rows) and self.rows[-1].closing == 0


def simulate(
    *,
    outstanding: Decimal,
    as_of: dt.date,
    terms: list[TermSpec],
    emi_day: int,
    method: str,
    emi_up: bool,
    prepayments: Sequence[Prepayment],
    option: str,
) -> Simulation:
    """The loan's schedule from `as_of` with `prepayments` applied under `option`."""
    kwargs = {"emi_day": emi_day, "method": method, "emi_up": emi_up}
    baseline = engine.build(outstanding, as_of, terms, **kwargs)  # type: ignore[arg-type]
    first_emi = baseline.rows[0].emi if baseline.rows else Decimal(0)
    if not prepayments or not baseline.rows:
        return Simulation(
            baseline.rows,
            baseline.end_date,
            baseline.total_interest,
            baseline.end_date,
            baseline.total_interest,
            Decimal(0),
            first_emi,
            first_emi,
            Decimal(0),
        )
    in_force = [
        replace(t, emi=first_emi, tenure_months=None)
        if option == TENURE and t.effective_from <= as_of
        else t
        for t in terms
    ]
    parts = [
        PartPayment(
            p.on,
            p.amount,
            option,
            len([r for r in baseline.rows if r.due_date > p.on]),
        )
        for p in sorted(prepayments, key=lambda p: p.on)
    ]
    after = engine.build(outstanding, as_of, in_force, part_payments=parts, **kwargs)  # type: ignore[arg-type]
    end = after.end_date or as_of
    new_emi = first_emi
    if option == EMI and after.rows:
        later = [r for r in after.rows if r.due_date > parts[-1].on]
        if later:
            new_emi = min(later[0].emi, first_emi)
    owed = outstanding - sum((r.principal for r in after.rows), start=Decimal(0))
    prepaid = sum((p.amount for p in prepayments if p.on <= end), start=Decimal(0))
    overpaid = max(prepaid - owed, Decimal(0))
    return Simulation(
        after.rows,
        end,
        after.total_interest,
        baseline.end_date,
        baseline.total_interest,
        baseline.total_interest - after.total_interest,
        first_emi,
        new_emi,
        overpaid,
    )
