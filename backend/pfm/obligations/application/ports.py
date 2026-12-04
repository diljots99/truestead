"""Ports of the obligations module (plan: ObligationFeed, AccountBalances, Clock, bill reader).

Owner modules (loans, cards) push through `feed`; ingestion hands over a typed `BillRead`;
categorisation supplies `RecurringProposalFeed`. Until those features exist the null adapters
below answer "nothing", and tests use the fakes in `tests/fakes`.
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Protocol

from pfm.accounts.application import obligation_port
from pfm.accounts.application.obligation_port import BalanceInfo

__all__ = [
    "AccountBalances",
    "BalanceInfo",
    "BillRead",
    "NullRecurringProposalFeed",
    "RecurringProposal",
    "RecurringProposalFeed",
    "balances",
    "proposals",
    "set_balances",
    "set_proposals",
]


class AccountBalances(Protocol):
    def balance_as_of(self, account_id: uuid.UUID, day: dt.date) -> BalanceInfo: ...


class _LedgerBalances:
    def balance_as_of(self, account_id: uuid.UUID, day: dt.date) -> BalanceInfo:
        return obligation_port.balance_as_of(account_id, day)


@dataclass(frozen=True)
class RecurringProposal:
    """A recurring payment categorisation detected (F05); accepted into a subscription."""

    id: uuid.UUID
    provider: str
    amount: Decimal
    schedule_kind: str
    last_seen: dt.date


class RecurringProposalFeed(Protocol):
    def get(self, proposal_id: uuid.UUID) -> RecurringProposal | None: ...


class NullRecurringProposalFeed:
    """Used until categorisation (005) provides proposals."""

    def get(self, proposal_id: uuid.UUID) -> RecurringProposal | None:
        return None


@dataclass(frozen=True)
class BillRead:
    """What a deterministic reader (ingestion, 004) hands over for one bill (research R6)."""

    reader_id: str
    reader_version: str
    sender: str | None
    consumer_number: str | None
    amount_due: Decimal
    due_date: dt.date
    currency: str = "INR"
    bill_number: str | None = None
    period_start: dt.date | None = None
    period_end: dt.date | None = None
    units_used: Decimal | None = None
    reading_previous: Decimal | None = None
    reading_current: Decimal | None = None
    previous_balance: Decimal | None = None
    current_charges: Decimal | None = None
    taxes: Decimal | None = None
    rebates: Decimal | None = None
    late_fees: Decimal | None = None
    amount_after_due: Decimal | None = None
    document_id: uuid.UUID | None = None
    extras: dict[str, str] = field(default_factory=dict)
    components: list[tuple[str, Decimal, str]] = field(default_factory=list)


_balances: AccountBalances = _LedgerBalances()
_proposals: RecurringProposalFeed = NullRecurringProposalFeed()


def balances() -> AccountBalances:
    return _balances


def set_balances(adapter: AccountBalances | None) -> None:
    global _balances
    _balances = adapter or _LedgerBalances()


def proposals() -> RecurringProposalFeed:
    return _proposals


def set_proposals(adapter: RecurringProposalFeed | None) -> None:
    global _proposals
    _proposals = adapter or NullRecurringProposalFeed()
