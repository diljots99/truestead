"""Property P&L, NOI and yield (research R6). Computed on read; nothing is stored.

Unknown stays Unknown: a missing value gives no yield, and no rent basis gives no vacancy loss.
Loan principal is never in NOI; interest sits below it.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from pfm.properties.domain.money import paise, percent2

HUNDRED = Decimal(100)


@dataclass(frozen=True)
class Pnl:
    rental_income: Decimal
    expenses: Mapping[str, Decimal]  # by type, net of recoveries
    total_expenses: Decimal
    noi: Decimal
    loan_interest: Decimal
    after_interest: Decimal
    gross_yield: Decimal | None
    net_yield: Decimal | None
    gross_yield_on_cost: Decimal | None
    net_yield_on_cost: Decimal | None
    vacancy_loss: Decimal | None  # None = unknown, never zero


def _yield(amount: Decimal, base: Decimal | None) -> Decimal | None:
    if base is None or base <= 0:
        return None
    return percent2(amount / base * HUNDRED)


def compute_pnl(
    rental_income: Decimal,
    expenses: Mapping[str, Decimal],
    recoveries: Mapping[str, Decimal],
    value: Decimal | None,
    cost: Decimal | None,
    loan_interest: Decimal,
    vacancy_loss: Decimal | None,
) -> Pnl:
    net: dict[str, Decimal] = {}
    for kind, amount in expenses.items():
        net[kind] = paise(amount - recoveries.get(kind, Decimal(0)))
    total = sum(net.values(), Decimal("0.00"))
    noi = paise(rental_income - total)
    return Pnl(
        rental_income=paise(rental_income),
        expenses=net,
        total_expenses=total,
        noi=noi,
        loan_interest=paise(loan_interest),
        after_interest=paise(noi - loan_interest),
        gross_yield=_yield(rental_income, value),
        net_yield=_yield(noi, value),
        gross_yield_on_cost=_yield(rental_income, cost),
        net_yield_on_cost=_yield(noi, cost),
        vacancy_loss=None if vacancy_loss is None else paise(vacancy_loss),
    )


def vacancy_loss(
    vacant_days: int,
    asking_rent: Decimal | None,
    last_rent: Decimal | None,
    days_in_month: int = 30,
) -> Decimal | None:
    """Vacant days x daily rent; the rent is the asking rent, else the last rent, else unknown."""
    basis = asking_rent if asking_rent is not None else last_rent
    if basis is None:
        return None
    return paise(basis / Decimal(days_in_month) * vacant_days)
