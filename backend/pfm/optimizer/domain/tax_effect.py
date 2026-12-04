"""Tax effect of a loan's interest per financial year (research R5).

The benefit in a financial year is `marginal x min(interest in that year x share, limit)` for a
qualifying loan under the old regime. A flat "rate x (1 - tax)" is wrong at the limit, so the
effective rate and the saving of any allocation both come from the per-year figures. Unknown tax
inputs apply no effect and say so; nothing is guessed.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from pfm.optimizer.domain.model import ONE, ZERO, LoanState, SimRow, Tax, q6

UNKNOWN_RATE = "Unknown: no marginal tax rate entered, so no tax effect is applied."
UNKNOWN_SHARE = (
    "Unknown: your share of this joint loan is not recorded, so the nominal rate is shown."
)
UNKNOWN_LIMIT = "Unknown: no deduction limit is known for this loan, so no tax effect is applied."
NEW_REGIME = "New regime: no deduction for this interest."


@dataclass(frozen=True)
class TaxContext:
    status: str  # applied | not_applicable | unknown
    note: str | None
    marginal: Decimal = ZERO
    limit: Decimal = ZERO
    share: Decimal = ONE


def fy_of(day: dt.date) -> int:
    """The Indian financial year (April to March) a date falls in, by its starting year."""
    return day.year if day.month >= 4 else day.year - 1


def context(loan: LoanState, tax: Tax) -> TaxContext:
    if loan.kind != "loan" or loan.tax_category == "none":
        return TaxContext("not_applicable", None)
    person = next((p for p in tax.persons if p.person_id == loan.person_id), None)
    if person is None or person.marginal_rate is None:
        return TaxContext("unknown", UNKNOWN_RATE)
    if person.regime == "new":
        return TaxContext("not_applicable", NEW_REGIME)
    if loan.responsibility_share is None:
        return TaxContext("unknown", UNKNOWN_SHARE)
    limit = next(
        (
            t.annual_limit
            for t in tax.limits
            if t.head == loan.tax_category and t.regime == person.regime
        ),
        None,
    )
    if limit is None:
        return TaxContext("unknown", UNKNOWN_LIMIT)
    return TaxContext("applied", None, person.marginal_rate, limit, loan.responsibility_share)


def benefit(rows: Sequence[SimRow], ctx: TaxContext) -> Decimal:
    """Total tax benefit over the rows, year by year."""
    if ctx.status != "applied":
        return ZERO
    per_year: dict[int, Decimal] = {}
    for row in rows:
        per_year[fy_of(row.due_date)] = per_year.get(fy_of(row.due_date), ZERO) + row.interest
    return sum(
        (ctx.marginal * min(i * ctx.share, ctx.limit) for i in per_year.values()), start=ZERO
    )


def effective_rate(loan: LoanState, ctx: TaxContext, baseline: Sequence[SimRow]) -> Decimal:
    """Nominal x (1 - marginal) while the next year's interest is within the limit; nominal above
    it (the marginal rupee of interest is not deductible then) and whenever tax is unknown."""
    if ctx.status != "applied":
        return loan.nominal_rate
    next_year = sum((r.interest for r in baseline[:12]), start=ZERO) * ctx.share
    if next_year > ctx.limit:
        return loan.nominal_rate
    return q6(loan.nominal_rate * (ONE - ctx.marginal))
