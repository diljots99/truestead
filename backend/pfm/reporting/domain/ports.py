"""Facts ports: everything a builder may read (plan.md, research R1).

Reporting stores no facts. Each protocol is implemented over another module's public application
layer in `infrastructure/facts.py`; tests use the in-memory fakes in `tests/unit/reporting`.
Null adapters stand in for features that are not available: their lines say "not available yet",
never zero.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from pfm.reporting.domain.classes import ReportClass


@dataclass(frozen=True)
class CategoryNode:
    id: uuid.UUID
    name: str
    parent_id: uuid.UUID | None
    kind: str  # income | expense
    is_uncategorised: bool = False
    flag: str | None = None  # interest | fees


@dataclass(frozen=True)
class AccountInfo:
    id: uuid.UUID  # ledger account id
    name: str
    ledger_type: str  # asset | liability | equity | income | expense
    report_class: ReportClass
    currency: str = "INR"
    last4: str | None = None  # only ever the masked tail of the account number
    classified: bool = True
    first_activity: dt.date | None = None
    financial_account_id: uuid.UUID | None = None


@dataclass(frozen=True)
class FlowRow:
    """Income or expense posted to a category: positive is income earned or money spent.

    `carrier_account_id` is the balance-sheet account that carried the entry (who held the money)."""

    category_id: uuid.UUID
    carrier_account_id: uuid.UUID | None
    on: dt.date
    amount: Decimal
    entry_id: uuid.UUID
    ledger_account_id: uuid.UUID | None = None


@dataclass(frozen=True)
class LegRow:
    """One posting leg: `net_debit` is debit minus credit."""

    entry_id: uuid.UUID
    ledger_account_id: uuid.UUID
    on: dt.date
    net_debit: Decimal


@dataclass(frozen=True)
class EquityPosting:
    ledger_account_id: uuid.UUID
    name: str
    net_credit: Decimal
    entry_ids: tuple[uuid.UUID, ...] = ()


@dataclass(frozen=True)
class TrialRow:
    account_id: uuid.UUID
    name: str
    ledger_type: str
    debit: Decimal
    credit: Decimal
    currency: str = "INR"


@dataclass(frozen=True)
class ShareFraction:
    person_id: uuid.UUID
    legal_pct: Decimal  # 0..100
    responsibility_pct: Decimal


@dataclass(frozen=True)
class Valuation:
    ledger_account_id: uuid.UUID
    market_value: Decimal | None  # None: no usable price (Unknown)
    cost: Decimal | None
    valuation_date: dt.date | None
    published_at: dt.datetime | None
    stale_after_days: int = 7
    label: str = ""
    stale: bool = False  # the owning module already judged the price out of date


@dataclass(frozen=True)
class FxRate:
    rate: Decimal  # rupees per unit of the foreign currency
    rate_date: dt.date


class LedgerFacts(Protocol):
    def category_tree(self, cutoff: dt.datetime) -> Sequence[CategoryNode]: ...
    def flows(self, start: dt.date, end: dt.date, cutoff: dt.datetime) -> Sequence[FlowRow]: ...
    def net_debits(
        self, as_of: dt.date, since: dt.date | None = None
    ) -> dict[uuid.UUID, Decimal]: ...
    def legs(self, start: dt.date, end: dt.date, touching: set[uuid.UUID]) -> Sequence[LegRow]: ...
    def equity_postings(self, start: dt.date, end: dt.date) -> Sequence[EquityPosting]: ...
    def trial_balance(self, as_of: dt.date) -> Sequence[TrialRow]: ...
    def locking_enabled(self) -> bool: ...
    def locked_months(self) -> set[str]: ...
    def tag_cutoff(self, months: list[str]) -> dt.datetime | None: ...


class AccountClassifier(Protocol):
    def accounts(self) -> dict[uuid.UUID, AccountInfo]: ...


class Shares(Protocol):
    def fractions(self, ledger_account_id: uuid.UUID, on: dt.date) -> tuple[ShareFraction, ...]: ...
    def person_name(self, person_id: uuid.UUID) -> str: ...
    def change_dates(
        self, ledger_account_id: uuid.UUID, start: dt.date, end: dt.date
    ) -> list[dt.date]: ...


class Valuations(Protocol):
    """Market values as of a date; None means the feature is not available yet."""

    def market_values(self, as_of: dt.date) -> dict[uuid.UUID, Valuation] | None: ...


class RealisedGains(Protocol):
    def total(self, start: dt.date, end: dt.date) -> Decimal | None: ...


class FxRates(Protocol):
    def rate(self, currency: str, on: dt.date) -> FxRate | None: ...


@dataclass(frozen=True)
class LoanScheduleRow:
    ledger_account_id: uuid.UUID
    name: str
    outstanding: Decimal
    next_due: dt.date | None = None
    emi: Decimal | None = None


class LoanSchedules(Protocol):
    def rows(self, as_of: dt.date) -> list[LoanScheduleRow] | None: ...


@dataclass(frozen=True)
class CardScheduleRow:
    ledger_account_id: uuid.UUID
    name: str
    outstanding: Decimal
    credit_limit: Decimal | None = None


class CardSchedules(Protocol):
    def rows(self, as_of: dt.date) -> list[CardScheduleRow] | None: ...


class NullValuations:
    def market_values(self, as_of: dt.date) -> dict[uuid.UUID, Valuation] | None:
        return None


class NullRealisedGains:
    def total(self, start: dt.date, end: dt.date) -> Decimal | None:
        return None


class NullFxRates:
    def rate(self, currency: str, on: dt.date) -> FxRate | None:
        return None


class NullLoanSchedules:
    def rows(self, as_of: dt.date) -> list[LoanScheduleRow] | None:
        return None


class NullCardSchedules:
    def rows(self, as_of: dt.date) -> list[CardScheduleRow] | None:
        return None


@dataclass(frozen=True)
class Facts:
    """Everything a builder reads, behind ports."""

    ledger: LedgerFacts
    accounts: AccountClassifier
    shares: Shares
    valuations: Valuations
    gains: RealisedGains
    fx: FxRates
    loans: LoanSchedules
    cards: CardSchedules
    now: dt.datetime
    today: dt.date
    retirement: Retirement | None = None


@dataclass(frozen=True)
class RetirementFlows:
    """Employer EPF/NPS contributions (income with an offsetting asset) and EPS (Q7)."""

    employer_contribution: Decimal
    eps: Decimal


class Retirement(Protocol):
    def flows(self, start: dt.date, end: dt.date) -> RetirementFlows | None: ...


class NullRetirement:
    def flows(self, start: dt.date, end: dt.date) -> RetirementFlows | None:
        return None
