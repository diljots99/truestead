"""In-memory fakes of the facts ports. Figures here are small and hand-computed in the tests."""

from __future__ import annotations

import datetime as dt
import typing
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal

from pfm.reporting.domain.classes import ReportClass
from pfm.reporting.domain.ports import (
    AccountInfo,
    CardScheduleRow,
    CategoryNode,
    EquityPosting,
    Facts,
    FlowRow,
    FxRate,
    LegRow,
    LoanScheduleRow,
    NullCardSchedules,
    NullFxRates,
    NullLoanSchedules,
    NullRealisedGains,
    NullRetirement,
    NullValuations,
    ShareFraction,
    TrialRow,
    Valuation,
)

D = Decimal
NOW = dt.datetime(2026, 12, 1, 6, 30, tzinfo=dt.UTC)
TODAY = dt.date(2026, 12, 1)


def uid(n: int) -> uuid.UUID:
    return uuid.UUID(int=n)


@dataclass
class FakeLedger:
    nodes: list[CategoryNode] = field(default_factory=list)
    flow_rows: list[FlowRow] = field(default_factory=list)
    leg_rows: list[LegRow] = field(default_factory=list)
    equity: list[EquityPosting] = field(default_factory=list)
    trial: list[TrialRow] = field(default_factory=list)
    locking: bool = False
    locked: set[str] = field(default_factory=set)
    cutoff: dt.datetime | None = None
    opening: dict[uuid.UUID, tuple[dt.date, Decimal]] = field(default_factory=dict)

    def category_tree(self, cutoff: dt.datetime) -> Sequence[CategoryNode]:
        return self.nodes

    def flows(self, start: dt.date, end: dt.date, cutoff: dt.datetime) -> Sequence[FlowRow]:
        return [r for r in self.flow_rows if start <= r.on <= end]

    def net_debits(self, as_of: dt.date, since: dt.date | None = None) -> dict[uuid.UUID, Decimal]:
        out: dict[uuid.UUID, Decimal] = {}
        for leg in self.leg_rows:
            if leg.on <= as_of and (since is None or leg.on >= since):
                out[leg.ledger_account_id] = out.get(leg.ledger_account_id, D(0)) + leg.net_debit
        return out

    def legs(self, start: dt.date, end: dt.date, touching: set[uuid.UUID]) -> Sequence[LegRow]:
        entries = {
            r.entry_id
            for r in self.leg_rows
            if start <= r.on <= end and r.ledger_account_id in touching
        }
        return [r for r in self.leg_rows if r.entry_id in entries]

    def equity_postings(self, start: dt.date, end: dt.date) -> Sequence[EquityPosting]:
        return self.equity

    def trial_balance(self, as_of: dt.date) -> Sequence[TrialRow]:
        return self.trial

    def locking_enabled(self) -> bool:
        return self.locking

    def locked_months(self) -> set[str]:
        return self.locked

    def tag_cutoff(self, months: list[str]) -> dt.datetime | None:
        return self.cutoff


@dataclass
class FakeAccounts:
    items: dict[uuid.UUID, AccountInfo] = field(default_factory=dict)

    def accounts(self) -> dict[uuid.UUID, AccountInfo]:
        return self.items


@dataclass
class FakeShares:
    table: dict[uuid.UUID, list[tuple[dt.date, tuple[ShareFraction, ...]]]] = field(
        default_factory=dict
    )

    def fractions(self, ledger_account_id: uuid.UUID, on: dt.date) -> tuple[ShareFraction, ...]:
        current: tuple[ShareFraction, ...] = ()
        for effective, shares in sorted(self.table.get(ledger_account_id, []), key=lambda t: t[0]):
            if effective <= on:
                current = shares
        return current

    def person_name(self, person_id: uuid.UUID) -> str:
        return f"Person {person_id.int}"

    def change_dates(
        self, ledger_account_id: uuid.UUID, start: dt.date, end: dt.date
    ) -> list[dt.date]:
        dates = sorted(d for d, _ in self.table.get(ledger_account_id, []))
        return [d for d in dates[1:] if start <= d <= end]


class FakeValuations:
    def __init__(
        self,
        values: dict[uuid.UUID, Valuation] | typing.Callable[[dt.date], dict[uuid.UUID, Valuation]],
    ) -> None:
        self.values = values

    def market_values(self, as_of: dt.date) -> dict[uuid.UUID, Valuation] | None:
        return self.values(as_of) if callable(self.values) else self.values


class FakeGains:
    def __init__(self, value: Decimal | None) -> None:
        self.value = value

    def total(self, start: dt.date, end: dt.date) -> Decimal | None:
        return self.value


class FakeFx:
    def __init__(self, rates: dict[str, Decimal]) -> None:
        self.rates = rates

    def rate(self, currency: str, on: dt.date) -> FxRate | None:
        rate = self.rates.get(currency)
        return None if rate is None else FxRate(rate, on - dt.timedelta(days=1))


class FakeLoans:
    def __init__(self, rows: list[LoanScheduleRow] | None) -> None:
        self._rows = rows

    def rows(self, as_of: dt.date) -> list[LoanScheduleRow] | None:
        return self._rows


class FakeCards:
    def __init__(self, rows: list[CardScheduleRow] | None) -> None:
        self._rows = rows

    def rows(self, as_of: dt.date) -> list[CardScheduleRow] | None:
        return self._rows


def acct(
    n: int, name: str, ledger_type: str, report_class: ReportClass, **kw: object
) -> AccountInfo:
    return AccountInfo(uid(n), name, ledger_type, report_class, **kw)  # type: ignore[arg-type]


def make_facts(
    ledger: FakeLedger,
    accounts: list[AccountInfo] | None = None,
    shares: FakeShares | None = None,
    **overrides: object,
) -> Facts:
    base: dict[str, object] = {
        "ledger": ledger,
        "accounts": FakeAccounts({a.id: a for a in accounts or []}),
        "shares": shares or FakeShares(),
        "valuations": NullValuations(),
        "gains": NullRealisedGains(),
        "fx": NullFxRates(),
        "loans": NullLoanSchedules(),
        "cards": NullCardSchedules(),
        "now": NOW,
        "today": TODAY,
        "retirement": NullRetirement(),
    }
    base.update(overrides)
    return Facts(**base)  # type: ignore[arg-type]


def share(person: int, legal: str, resp: str | None = None) -> ShareFraction:
    return ShareFraction(uid(person), D(legal), D(resp if resp is not None else legal))
