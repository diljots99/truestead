"""Ports (research R2): how the optimizer reads other modules, one protocol per upstream need.

Adapters in `optimizer.infrastructure.adapters` call the owning module's public `application`
layer; `fallbacks.py` supplies owner-entered or "not available" values where the owning module
does not exist yet. `snapshot.build()` is the only code that calls these.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from pfm.identity.application.membership import Actor
from pfm.optimizer.domain.model import (
    AssetHolding,
    DebtHealth,
    Dues,
    Emergency,
    Forecast,
    Liquidity,
    LoanState,
    Simulator,
    Tax,
)


@dataclass(frozen=True)
class LoanBookResult:
    loans: list[LoanState]
    notes: list[str]
    available: bool = True


class LoanBook(Protocol):
    """Loans the actor may see, and the prepayments recorded on them (F05)."""

    def loans(self, actor: Actor, as_of: dt.date, legal_view: bool) -> LoanBookResult: ...

    def prepayments(
        self, actor: Actor, loan_id: str, since: dt.date
    ) -> list[tuple[dt.date, Decimal]] | None: ...


class CardBalances(Protocol):
    def loans(self, actor: Actor, as_of: dt.date) -> LoanBookResult: ...


class EmergencyTarget(Protocol):
    def target(self, as_of: dt.date, monthly_emis: Decimal) -> Emergency: ...


class GrowthRates(Protocol):
    def holdings(self, actor: Actor, as_of: dt.date) -> tuple[AssetHolding, ...]: ...


class LiquidityTiers(Protocol):
    def liquidity(
        self, actor: Actor, as_of: dt.date, source_account_ids: tuple[str, ...]
    ) -> Liquidity: ...


class DueAmounts(Protocol):
    def dues(self, actor: Actor, as_of: dt.date) -> Dues: ...


class ForecastLowPath(Protocol):
    def forecast(
        self, actor: Actor, as_of: dt.date, source_account_ids: tuple[str, ...]
    ) -> Forecast: ...


class DebtHealthSource(Protocol):
    def health(self, actor: Actor, as_of: dt.date) -> DebtHealth: ...


class TaxContext(Protocol):
    owns_inputs: bool  # True when the Tax planner (F14) supplies the values

    def tax(self, as_of: dt.date) -> Tax: ...


class Reminders(Protocol):
    """F10 reminders for a plan's monthly extra: created and removed on the owner's action."""

    def create(self, plan_id: uuid.UUID, label: str, amount: Decimal, start: dt.date) -> str: ...

    def cancel(self, reminder_id: str) -> None: ...


@dataclass
class Ports:
    simulator: Simulator
    loan_book: LoanBook
    cards: CardBalances
    emergency: EmergencyTarget
    growth: GrowthRates
    liquidity: LiquidityTiers
    dues: DueAmounts
    forecast: ForecastLowPath
    health: DebtHealthSource
    tax: TaxContext
    reminders: Reminders


_override: Ports | None = None
_factory: Callable[[], Ports] | None = None


def set_factory(factory: Callable[[], Ports] | None) -> None:
    """The composition root registers the real adapters here at startup."""
    global _factory
    _factory = factory


def set_ports(ports: Ports | None) -> None:
    """Tests install fakes."""
    global _override
    _override = ports


def get() -> Ports:
    if _override is not None:
        return _override
    if _factory is None:
        raise RuntimeError("the optimizer has no adapters registered")
    return _factory()
