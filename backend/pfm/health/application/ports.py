"""Input ports (research R2). Each returns plain DTOs for one query, or `Unknown`.

Health holds no financial fact: every figure comes from the module that owns it, through an
adapter in `pfm.health.infrastructure.adapters`. A provider that is not built yet is bound to a
stub that returns `Unknown(Reason.PROVIDER_NOT_AVAILABLE)`."""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Protocol

from pfm.health.domain.types import StaleAccount, Unknown


@dataclass(frozen=True)
class Query:
    """Who is asking about what: scope (None = household), basis, date, and the viewer."""

    person: uuid.UUID | None
    basis: str
    as_of: dt.date
    today: dt.date
    is_owner: bool
    actor_person: uuid.UUID
    user_id: int


@dataclass(frozen=True)
class MonthFlow:
    month: str  # YYYY-MM
    income: Decimal
    expenses: Decimal
    uncategorised: Decimal = Decimal(0)


@dataclass(frozen=True)
class Tiers:
    available: Decimal
    accessible_with_notice: Decimal
    unvalued_items: int = 0
    held_by_other: bool = False


@dataclass(frozen=True)
class Assets:
    total_assets: Decimal
    investments: Decimal
    unvalued_investments: int = 0
    uncovered_types: tuple[str, ...] = ()
    held_by_other: bool = False


@dataclass(frozen=True)
class Emis:
    """EMIs due in each requested month (loans and cards), the current monthly total, and a flag
    for any loan whose instalment is not recorded. Card revolving balances are not EMIs."""

    due_by_month: dict[str, Decimal]
    current_monthly: Decimal
    unknown_loans: int = 0
    held_by_other: bool = False


@dataclass(frozen=True)
class EssentialSpend:
    average_monthly: Decimal
    months: int = 6


@dataclass(frozen=True)
class CardUtilisation:
    used: Decimal
    limit: Decimal


@dataclass(frozen=True)
class InsuranceCover:
    cover: Decimal
    target: Decimal


@dataclass(frozen=True)
class CreditScoreReading:
    score: Decimal
    scale_min: Decimal
    scale_max: Decimal
    report_date: dt.date


@dataclass(frozen=True)
class GoalsStatus:
    on_track: int
    active: int
    unknown_status: tuple[str, ...] = field(default_factory=tuple)


class CashFlowPort(Protocol):
    def monthly(self, q: Query, months: list[str]) -> list[MonthFlow] | Unknown: ...


class LiquidityPort(Protocol):
    def tiers(self, q: Query) -> Tiers | Unknown: ...


class AssetPort(Protocol):
    def totals(self, q: Query) -> Assets | Unknown: ...


class DebtPort(Protocol):
    def emis(self, q: Query, months: list[str]) -> Emis | Unknown: ...


class EssentialSpendPort(Protocol):
    def average(self, q: Query, months: int = 6) -> EssentialSpend | None:
        """None when no category is marked essential (all expenses are then used)."""
        ...


class FreshnessPort(Protocol):
    def stale_accounts(self, q: Query, days: int = 35) -> list[StaleAccount]: ...


class CardUtilisationPort(Protocol):
    def overall(self, q: Query) -> CardUtilisation | Unknown: ...


class InsurancePort(Protocol):
    def cover(self, q: Query) -> InsuranceCover | Unknown: ...


class CreditScorePort(Protocol):
    def latest(self, q: Query) -> CreditScoreReading | Unknown: ...


class GoalsPort(Protocol):
    def progress(self, q: Query) -> GoalsStatus | Unknown: ...


@dataclass(frozen=True)
class Ports:
    cash_flow: CashFlowPort
    liquidity: LiquidityPort
    assets: AssetPort
    debt: DebtPort
    essential: EssentialSpendPort
    freshness: FreshnessPort
    card_utilisation: CardUtilisationPort
    insurance: InsurancePort
    credit_score: CreditScorePort
    goals: GoalsPort


_bound: Ports | None = None


def bind(ports: Ports | None) -> None:
    """Install the adapters (composition root) or a test's fakes; None clears them."""
    global _bound
    _bound = ports


def current() -> Ports:
    if _bound is None:
        from pfm.health.infrastructure.adapters import default_ports

        return default_ports()
    return _bound
