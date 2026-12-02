"""Fixed and recurring deposits: dates, projections and closing arithmetic (research R9).

Pure and exact: every calculation uses `Decimal` at high precision and is rounded to paisa only
when it is shown. A projection is an estimate under stated assumptions and is never a balance.
"""

from __future__ import annotations

import calendar
import datetime as dt
from dataclasses import dataclass
from decimal import Decimal, localcontext

PRECISION = 50
PERIODS_PER_YEAR = {"monthly": 12, "quarterly": 4, "half_yearly": 2, "yearly": 1}
STEP_MONTHS = {"monthly": 1, "quarterly": 3, "half_yearly": 6, "yearly": 12}
COMPOUNDINGS = (*PERIODS_PER_YEAR, "simple")
PAYOUTS = ("cumulative", "monthly", "quarterly", "half_yearly", "yearly", "on_maturity")
AUTO_RENEW = ("none", "principal", "principal_and_interest")
DAYS_IN_YEAR = Decimal(365)


class DepositRuleError(ValueError):
    """The terms can't describe a deposit."""


def add_months(day: dt.date, months: int) -> dt.date:
    """The same day of the month `months` later, or the last day when that month is shorter."""
    index = day.year * 12 + day.month - 1 + months
    year, month = index // 12, index % 12 + 1
    return dt.date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def maturity_date(start: dt.date, months: int, days: int) -> dt.date:
    """Start date plus whole months, then days."""
    if months < 0 or days < 0 or months + days == 0:
        raise DepositRuleError("A deposit needs a tenure of at least a day.")
    return add_months(start, months) + dt.timedelta(days=days)


def whole_months(start: dt.date, end: dt.date) -> int:
    """Complete months from `start` to `end`."""
    months = (end.year - start.year) * 12 + end.month - start.month
    return months - 1 if add_months(start, months) > end else months


@dataclass(frozen=True)
class Projection:
    """What a deposit is expected to pay at maturity, under stated assumptions."""

    maturity_amount: Decimal  # full precision
    method: str


def fd_projection(
    principal: Decimal, rate_pct: Decimal, compounding: str, start: dt.date, maturity: dt.date
) -> Projection:
    """Compound interest for whole compounding periods, then simple interest on the remaining
    days at actual/365: the usual Indian bank method. `simple` is simple interest throughout."""
    if principal <= 0 or rate_pct <= 0 or maturity <= start:
        raise DepositRuleError(
            "A fixed deposit needs a principal, a rate and a later maturity date."
        )
    if compounding not in COMPOUNDINGS:
        raise DepositRuleError("Compounding is monthly, quarterly, half-yearly, yearly or simple.")
    with localcontext() as ctx:
        ctx.prec = PRECISION
        rate = rate_pct / 100
        if compounding == "simple":
            days = Decimal((maturity - start).days)
            return Projection(
                principal * (1 + rate * days / DAYS_IN_YEAR),
                "Simple interest on the actual days at actual/365",
            )
        step = STEP_MONTHS[compounding]
        periods = whole_months(start, maturity) // step
        remaining = (maturity - add_months(start, periods * step)).days
        grown = principal * (1 + rate / PERIODS_PER_YEAR[compounding]) ** periods
        amount = grown * (1 + rate * Decimal(remaining) / DAYS_IN_YEAR)
    return Projection(
        amount,
        f"{compounding.replace('_', '-').capitalize()} compounding for whole periods, "
        "simple interest on remaining days (actual/365)",
    )


def rd_projection(
    instalment: Decimal, rate_pct: Decimal, start: dt.date, maturity: dt.date
) -> Projection:
    """Each monthly instalment grows at the rate compounded quarterly for the months it stays
    in the deposit, so the first instalment earns for the whole tenure."""
    months = whole_months(start, maturity)
    if instalment <= 0 or rate_pct <= 0 or months < 1:
        raise DepositRuleError("A recurring deposit needs an instalment, a rate and a tenure.")
    with localcontext() as ctx:
        ctx.prec = PRECISION
        quarterly = 1 + rate_pct / 100 / 4
        total = sum(
            (instalment * quarterly ** (Decimal(months - n) / 3) for n in range(months)),
            Decimal(0),
        )
    return Projection(
        total,
        "Quarterly compounding on each monthly instalment for the months it stays in the deposit",
    )


@dataclass(frozen=True)
class Closing:
    """How a deposit's final payout differs from its ledger balance."""

    kind: str  # none | final_interest | penalty
    amount: Decimal  # gross final interest, or the penalty


def closing(balance: Decimal, payout: Decimal, tds: Decimal) -> Closing:
    """The ledger balance, the net payout received and the tax withheld give what must be posted
    first: interest when more was paid than held, a penalty when less."""
    if payout < 0 or tds < 0:
        raise DepositRuleError("The payout and tax can't be negative.")
    delta = payout + tds - balance
    if delta > 0:
        if tds > delta:
            raise DepositRuleError("Tax can't be more than the final interest.")
        return Closing("final_interest", delta)
    if delta < 0:
        if tds > 0:
            raise DepositRuleError("Tax is only withheld from interest, not from a penalty case.")
        return Closing("penalty", -delta)
    if tds > 0:
        raise DepositRuleError("Tax was withheld but no interest was paid.")
    return Closing("none", Decimal(0))
