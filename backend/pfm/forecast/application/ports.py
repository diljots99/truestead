"""Source ports (research R1): how the forecast reads other modules, and what it may ask them to do.

Adapters in `forecast.infrastructure.adapters` implement these against the other modules'
`application` layers. A source that is not available returns nothing and is listed as "not yet
tracked" in the assumptions: never as zero (research R4).
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Protocol

from pfm.forecast.domain.model import AccountState, ExpectedItem, SpendEntry


@dataclass(frozen=True)
class IncomeCandidate:
    """A recurring-credit pattern in the ledger (F04 `recurring_candidates`, kind income)."""

    ref: str
    account_id: str
    amount: Decimal
    range_low: Decimal
    range_high: Decimal
    day_of_month: int
    sample_entry_ids: tuple[str, ...]
    kind: str = "salary"


@dataclass(frozen=True)
class ActualEntry:
    account_id: str
    day: dt.date
    direction: str
    amount: Decimal
    label: str


class AccountsPort(Protocol):
    def accounts(self, person_id: uuid.UUID | None, as_of: dt.date) -> list[AccountState]: ...

    def visible_ids(self, actor: object) -> set[str]: ...


class ItemsPort(Protocol):
    name: str
    available: bool

    def items(
        self, as_of: dt.date, end: dt.date, accounts: list[AccountState]
    ) -> list[ExpectedItem]: ...


class SpendPort(Protocol):
    available: bool

    def entries(self, as_of: dt.date, months: int) -> list[SpendEntry]: ...


class CandidatesPort(Protocol):
    def income_candidates(self) -> list[IncomeCandidate]: ...


class LedgerWritePort(Protocol):
    def create_recurring_income(
        self, name: str, account_id: str, amount: Decimal, day_of_month: int, start: dt.date
    ) -> str: ...


class WorthPort(Protocol):
    available: bool

    def net_worth(self, as_of: dt.date) -> Decimal | None: ...

    def savings_ytd(self, as_of: dt.date) -> Decimal | None: ...

    def loan_outstanding(self, on: dt.date) -> Decimal | None: ...


class ActualsPort(Protocol):
    def total_balance(self, account_ids: list[str], day: dt.date) -> Decimal | None: ...

    def closed(self, account_ids: list[str], day: dt.date) -> list[str]: ...

    def entries(
        self, account_ids: list[str], start: dt.date, end: dt.date
    ) -> list[ActualEntry]: ...


class AlertsPort(Protocol):
    def raise_low_balance(
        self, account_id: str, first_breach: dt.date, kind: str
    ) -> str | None: ...

    def clear_low_balance(self, ref: str) -> None: ...


# ---------------------------------------------------------------- null adapters


@dataclass
class NullItems:
    name: str
    available: bool = False

    def items(
        self, as_of: dt.date, end: dt.date, accounts: list[AccountState]
    ) -> list[ExpectedItem]:
        return []


class NullSpend:
    available = False

    def entries(self, as_of: dt.date, months: int) -> list[SpendEntry]:
        return []


class NullCandidates:
    def income_candidates(self) -> list[IncomeCandidate]:
        return []


class NullWorth:
    available = False

    def net_worth(self, as_of: dt.date) -> Decimal | None:
        return None

    def savings_ytd(self, as_of: dt.date) -> Decimal | None:
        return None

    def loan_outstanding(self, on: dt.date) -> Decimal | None:
        return None


class NullActuals:
    def total_balance(self, account_ids: list[str], day: dt.date) -> Decimal | None:
        return None

    def closed(self, account_ids: list[str], day: dt.date) -> list[str]:
        return []

    def entries(self, account_ids: list[str], start: dt.date, end: dt.date) -> list[ActualEntry]:
        return []


class NullAlerts:
    def raise_low_balance(self, account_id: str, first_breach: dt.date, kind: str) -> str | None:
        return None

    def clear_low_balance(self, ref: str) -> None:
        return None


class NullLedgerWrite:
    def create_recurring_income(
        self, name: str, account_id: str, amount: Decimal, day_of_month: int, start: dt.date
    ) -> str:
        raise NotImplementedError("the ledger's recurring-item interface is not connected")


@dataclass
class Ports:
    accounts: AccountsPort
    sources: list[ItemsPort] = field(default_factory=list)
    spend: SpendPort = field(default_factory=NullSpend)
    candidates: CandidatesPort = field(default_factory=NullCandidates)
    ledger_write: LedgerWritePort = field(default_factory=NullLedgerWrite)
    worth: WorthPort = field(default_factory=NullWorth)
    actuals: ActualsPort = field(default_factory=NullActuals)
    alerts: AlertsPort = field(default_factory=NullAlerts)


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
        raise RuntimeError("the forecast has no source adapters registered")
    return _factory()
