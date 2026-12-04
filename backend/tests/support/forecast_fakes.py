"""In-memory fakes for the forecast's source ports (T012)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from pfm.forecast.application import ports
from pfm.forecast.domain.model import AccountState, ExpectedItem, SpendEntry


class FakeAccounts:
    def __init__(self, accounts: list[AccountState]) -> None:
        self._accounts = accounts
        self.hidden: set[str] = set()

    def accounts(self, person_id: uuid.UUID | None, as_of: dt.date) -> list[AccountState]:
        return list(self._accounts)

    def visible_ids(self, actor: Any) -> set[str]:
        return {a.id for a in self._accounts} - self.hidden


class FakeItems:
    def __init__(self, name: str, items: list[ExpectedItem], available: bool = True) -> None:
        self.name, self.available, self._items = name, available, items

    def items(
        self, as_of: dt.date, end: dt.date, accounts: list[AccountState]
    ) -> list[ExpectedItem]:
        return list(self._items)


class FakeSpend:
    def __init__(self, entries: list[SpendEntry]) -> None:
        self._entries = entries
        self.available = True

    def entries(self, as_of: dt.date, months: int) -> list[SpendEntry]:
        return list(self._entries)


class FakeCandidates:
    def __init__(self, candidates: list[ports.IncomeCandidate]) -> None:
        self.candidates = candidates

    def income_candidates(self) -> list[ports.IncomeCandidate]:
        return list(self.candidates)


class FakeLedgerWrite:
    def __init__(self) -> None:
        self.created: list[tuple[str, str, Decimal, int]] = []

    def create_recurring_income(
        self, name: str, account_id: str, amount: Decimal, day_of_month: int, start: dt.date
    ) -> str:
        self.created.append((name, account_id, amount, day_of_month))
        return str(uuid.uuid4())


class FakeWorth:
    available = True

    def __init__(
        self, net_worth: Decimal | None, savings: Decimal | None, loan: Decimal | None
    ) -> None:
        self._values = (net_worth, savings, loan)

    def net_worth(self, as_of: dt.date) -> Decimal | None:
        return self._values[0]

    def savings_ytd(self, as_of: dt.date) -> Decimal | None:
        return self._values[1]

    def loan_outstanding(self, on: dt.date) -> Decimal | None:
        return self._values[2]


class FakeActuals:
    def __init__(self) -> None:
        self.balances: dict[dt.date, Decimal] = {}
        self.closed_ids: list[str] = []
        self.rows: list[ports.ActualEntry] = []

    def total_balance(self, account_ids: list[str], day: dt.date) -> Decimal | None:
        return self.balances.get(day)

    def closed(self, account_ids: list[str], day: dt.date) -> list[str]:
        return [a for a in account_ids if a in self.closed_ids]

    def entries(
        self, account_ids: list[str], start: dt.date, end: dt.date
    ) -> list[ports.ActualEntry]:
        return [r for r in self.rows if start <= r.day <= end]


class FakeAlerts:
    def __init__(self) -> None:
        self.raised: list[tuple[str, dt.date, str]] = []
        self.cleared: list[str] = []

    def raise_low_balance(self, account_id: str, first_breach: dt.date, kind: str) -> str | None:
        self.raised.append((account_id, first_breach, kind))
        return f"alert-{len(self.raised)}"

    def clear_low_balance(self, ref: str) -> None:
        self.cleared.append(ref)


def install(
    accounts: list[AccountState],
    items: list[ExpectedItem] | None = None,
    spend: list[SpendEntry] | None = None,
    **extra: Any,
) -> ports.Ports:
    p = ports.Ports(
        accounts=FakeAccounts(accounts),
        sources=[FakeItems("fake", items or [])],
        spend=FakeSpend(spend or []),
        **extra,
    )
    ports.set_ports(p)
    return p
