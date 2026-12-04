"""The four main metrics (research R4). Sum over sum, so a bonus month does not distort."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from pfm.health.domain.types import Reason

ZERO = Decimal(0)


@dataclass(frozen=True)
class MonthFlowFigures:
    month: str
    income: Decimal
    expenses: Decimal


def savings_rate(months: Sequence[MonthFlowFigures]) -> Decimal | Reason:
    """Net savings over income. Negative stays negative (the band clamps it to 0)."""
    income = sum((m.income for m in months), ZERO)
    if income <= 0:
        return Reason.NO_INCOME
    expenses = sum((m.expenses for m in months), ZERO)
    return (income - expenses) / income


def debt_service_ratio(emis_due: Decimal, income: Decimal) -> Decimal | Reason:
    """sum of (EMIs due) ÷ sum of (income) over the same months; no EMIs is 0%."""
    if income <= 0:
        return Reason.NO_INCOME
    return emis_due / income


def liquidity_months(
    available: Decimal, accessible_with_notice: Decimal, essential_monthly: Decimal, emi: Decimal
) -> Decimal | Reason:
    """(available now + accessible with notice) ÷ (essential spending + current monthly EMIs)."""
    costs = essential_monthly + emi
    if costs <= 0:
        return Reason.NO_INCOME
    return (available + accessible_with_notice) / costs


def investment_share(investments: Decimal, total_assets: Decimal) -> Decimal | Reason:
    if total_assets <= 0:
        return Reason.NO_ASSETS
    return investments / total_assets
