"""In-memory ports for the goals fixture command and tests (F14): synthetic data, never real."""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal

from pfm.goals.application import ports as p
from pfm.goals.domain.types import Tier


class FakeAccounts:
    def __init__(self) -> None:
        self.items: dict[uuid.UUID, p.SourceValue] = {}
        self.unavailable = False

    def put(self, source: p.SourceValue) -> p.SourceValue:
        self.items[source.id] = source
        return source

    def values(
        self, ids: list[uuid.UUID], as_of: dt.date, basis: str
    ) -> dict[uuid.UUID, p.SourceValue] | p.Unavailable:
        if self.unavailable:
            return p.Unavailable()
        return {i: self.items[i] for i in ids if i in self.items}

    def share_of(self, person_id: uuid.UUID, account_id: uuid.UUID, as_of: dt.date) -> Decimal:
        item = self.items.get(account_id)
        if item is None or item.value_inr in (None, Decimal(0)):
            return Decimal(1) if item and person_id in item.shares else Decimal(0)
        return item.shares.get(person_id, Decimal(0)) / item.value_inr


class FakeHoldings(FakeAccounts):
    pass


class FakeTiers:
    def __init__(self, default: Tier = Tier.AVAILABLE_NOW) -> None:
        self.default = default
        self.by_ref: dict[p.Ref, Tier] = {}
        self.unavailable = False

    def tiers(self, refs: list[p.Ref], as_of: dt.date) -> dict[p.Ref, Tier] | p.Unavailable:
        if self.unavailable:
            return p.Unavailable()
        return {r: self.by_ref.get(r, self.default) for r in refs}


class FakeEssential:
    def __init__(self) -> None:
        self.result: p.Essential | p.Unavailable = p.Essential(Decimal("50000"), False)

    def monthly_average(self, months: int, as_of: dt.date) -> p.Essential | p.Unavailable:
        return self.result


class FakeEmi:
    def __init__(self) -> None:
        self.result: Decimal | p.Unavailable = Decimal("10000")

    def current_monthly_total(self, as_of: dt.date) -> Decimal | p.Unavailable:
        return self.result


class FakeFlows:
    def __init__(self) -> None:
        self.accounts: dict[uuid.UUID, dict[str, p.Flow]] = {}
        self.holdings: dict[uuid.UUID, dict[str, p.Flow]] = {}
        self.unavailable = False

    def account_flows(
        self, account_ids: list[uuid.UUID], months: list[str]
    ) -> dict[uuid.UUID, dict[str, p.Flow]] | p.Unavailable:
        if self.unavailable:
            return p.Unavailable()
        return {a: self.accounts.get(a, {}) for a in account_ids}

    def holding_flows(
        self, holding_ids: list[uuid.UUID], months: list[str]
    ) -> dict[uuid.UUID, dict[str, p.Flow]] | p.Unavailable:
        if self.unavailable:
            return p.Unavailable()
        return {h: self.holdings.get(h, {}) for h in holding_ids}


class FakeSavings:
    def __init__(self) -> None:
        self.result: p.Savings | p.Unavailable = p.Savings(Decimal("20000"), Decimal("80000"))

    def monthly_averages(self, as_of: dt.date) -> p.Savings | p.Unavailable:
        return self.result


class FakeEntries:
    def __init__(self) -> None:
        self.items: dict[uuid.UUID, p.ExpenseEntry] = {}

    def get_expenses(self, entry_ids: list[uuid.UUID]) -> dict[uuid.UUID, p.ExpenseEntry]:
        return {i: self.items[i] for i in entry_ids if i in self.items}


class FakeNotifier:
    def __init__(self) -> None:
        self.sent: list[tuple[list[uuid.UUID], str, uuid.UUID, str]] = []

    def notify(
        self, person_ids: list[uuid.UUID], kind: str, goal_id: uuid.UUID, goal_name: str
    ) -> None:
        self.sent.append((list(person_ids), kind, goal_id, goal_name))


class Fakes:
    def __init__(self) -> None:
        self.accounts = FakeAccounts()
        self.holdings = FakeHoldings()
        self.tiers = FakeTiers()
        self.essential = FakeEssential()
        self.emi = FakeEmi()
        self.flows = FakeFlows()
        self.savings = FakeSavings()
        self.entries = FakeEntries()
        self.notifier = FakeNotifier()

    def ports(self) -> p.Ports:
        return p.Ports(
            accounts=self.accounts,
            holdings=self.holdings,
            tiers=self.tiers,
            essential=self.essential,
            emi=self.emi,
            flows=self.flows,
            savings=self.savings,
            entries=self.entries,
            notifier=self.notifier,
        )

    def account(
        self,
        value: str | None,
        *,
        shares: dict[uuid.UUID, Decimal] | None = None,
        label: str = "Savings",
        **extra: object,
    ) -> uuid.UUID:
        """Add an account worth `value` INR (None = Unknown); returns its id."""
        from pfm.common.ids import uuid7

        aid = uuid7()
        amount = None if value is None else Decimal(value)
        self.accounts.put(
            p.SourceValue(
                kind="account",
                id=aid,
                label=label,
                last4="1234",
                value_inr=amount,
                unknown_reason="no_balance" if amount is None else None,
                shares=shares or {},
                as_of=dt.date(2026, 11, 30),
                **extra,  # type: ignore[arg-type]
            )
        )
        return aid


@contextmanager
def bound() -> Iterator[Fakes]:
    fakes = Fakes()
    p.bind(fakes.ports())
    try:
        yield fakes
    finally:
        p.bind(None)
