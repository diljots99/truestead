"""Consumer-side ports (research R2, Principle VII). Goals reads other modules only through these.

Every port returns plain DTOs, or `Unavailable` when its provider does not exist or cannot answer.
`Unavailable` becomes Unknown in the figures; it is never turned into zero (Principle I).
Adapters live in `pfm.goals.infrastructure.adapters`; tests bind fakes with `bind()`.
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Protocol

from pfm.goals.domain.types import Tier

Ref = tuple[str, uuid.UUID]  # (source kind "account" | "holding", source id)


@dataclass(frozen=True)
class Unavailable:
    reason: str = "provider_not_available"


@dataclass(frozen=True)
class SourceValue:
    """One account or holding as of a date. `value_inr` None means Unknown, with a reason."""

    kind: str
    id: uuid.UUID
    label: str
    last4: str | None = None
    value_inr: Decimal | None = None
    unknown_reason: str | None = None
    # each holder's INR share of the value on the chosen basis; adds up to value_inr
    shares: dict[uuid.UUID, Decimal] = field(default_factory=dict)
    as_of: dt.date | None = None
    fact_status: str = "Derived"
    cost_inr: Decimal | None = None
    asset_type: str = "cash_savings"
    contractual_rate: Decimal | None = None
    maturity_date: dt.date | None = None
    account_rate: Decimal | None = None
    declared_rate: Decimal | None = None
    state: str = "live"  # live | closed | sold
    fx_rate_date: dt.date | None = None


@dataclass(frozen=True)
class Flow:
    """One month's net movement of a source: contribution (money in less out) and growth."""

    contribution: Decimal
    growth: Decimal = Decimal(0)


@dataclass(frozen=True)
class Essential:
    average_monthly: Decimal
    all_categories_fallback: bool


@dataclass(frozen=True)
class Savings:
    average_savings: Decimal | None
    disposable_income: Decimal | None


@dataclass(frozen=True)
class ExpenseEntry:
    entry_id: uuid.UUID
    amount: Decimal
    entry_date: dt.date
    category: str | None = None


class AccountsPort(Protocol):
    def values(
        self, ids: list[uuid.UUID], as_of: dt.date, basis: str
    ) -> dict[uuid.UUID, SourceValue] | Unavailable: ...

    def share_of(self, person_id: uuid.UUID, account_id: uuid.UUID, as_of: dt.date) -> Decimal:
        """The person's fraction (0 to 1) of the account; zero when they do not hold or bear it."""
        ...


class HoldingsPort(Protocol):
    def values(
        self, ids: list[uuid.UUID], as_of: dt.date, basis: str
    ) -> dict[uuid.UUID, SourceValue] | Unavailable: ...

    def share_of(self, person_id: uuid.UUID, holding_id: uuid.UUID, as_of: dt.date) -> Decimal: ...


class LiquidityTierPort(Protocol):
    def tiers(self, refs: list[Ref], as_of: dt.date) -> dict[Ref, Tier] | Unavailable: ...


class EssentialSpendingPort(Protocol):
    def monthly_average(self, months: int, as_of: dt.date) -> Essential | Unavailable: ...


class EmiPort(Protocol):
    def current_monthly_total(self, as_of: dt.date) -> Decimal | Unavailable: ...


class ContributionFlowPort(Protocol):
    def account_flows(
        self, account_ids: list[uuid.UUID], months: list[str]
    ) -> dict[uuid.UUID, dict[str, Flow]] | Unavailable: ...

    def holding_flows(
        self, holding_ids: list[uuid.UUID], months: list[str]
    ) -> dict[uuid.UUID, dict[str, Flow]] | Unavailable: ...


class SavingsPort(Protocol):
    def monthly_averages(self, as_of: dt.date) -> Savings | Unavailable: ...


class EntryLookupPort(Protocol):
    def get_expenses(self, entry_ids: list[uuid.UUID]) -> dict[uuid.UUID, ExpenseEntry]:
        """Posted expense entries by id; an id that is not a posted expense is absent."""
        ...


class NotifierPort(Protocol):
    def notify(
        self, person_ids: list[uuid.UUID], kind: str, goal_id: uuid.UUID, goal_name: str
    ) -> None: ...


@dataclass(frozen=True)
class Ports:
    accounts: AccountsPort
    holdings: HoldingsPort
    tiers: LiquidityTierPort
    essential: EssentialSpendingPort
    emi: EmiPort
    flows: ContributionFlowPort
    savings: SavingsPort
    entries: EntryLookupPort
    notifier: NotifierPort


_bound: Ports | None = None


def bind(ports: Ports | None) -> None:
    """Install fakes (tests) or the adapters; None clears them."""
    global _bound
    _bound = ports


def current() -> Ports:
    if _bound is None:
        from pfm.goals.infrastructure.adapters import default_ports

        return default_ports()
    return _bound
