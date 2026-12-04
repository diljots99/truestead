"""Synthetic F11 household: 14 months of history for three liquid accounts (T122).

Everything is made up and generated from a fixed seed. A "truth" list of postings stands in for the
ledger; the ports below answer from it as of any date, so a forecast made on a past Monday sees
only what was known then, and the real balance on a later date is what actually happened.
"""

from __future__ import annotations

import datetime as dt
import random
import uuid
from decimal import Decimal

from pfm.forecast.application import ports
from pfm.forecast.domain.model import AccountState, ExpectedItem, SpendEntry
from tests.support import forecast_fakes as fakes

D = dt.date
HDFC = str(uuid.UUID(int=101))
SBI = str(uuid.UUID(int=102))
CASH = str(uuid.UUID(int=103))
GROCERY = str(uuid.UUID(int=201))
FUEL = str(uuid.UUID(int=202))
OPENING_DAY = D(2025, 9, 30)
END = D(2027, 1, 31)
OPENING = {HDFC: Decimal(300000), SBI: Decimal(150000), CASH: Decimal(100000)}
NAMES = {HDFC: "HDFC Savings", SBI: "SBI Savings", CASH: "Cash"}
RECURRING = (  # day of month, account, signed amount, ref, class, source kind
    (28, HDFC, Decimal(180000), "salary", "other", "recurring"),
    (3, HDFC, Decimal(-41000), "emi:home", "committed", "emi"),
    (5, HDFC, Decimal(-25000), "bill:rent", "committed", "obligation"),
    (10, HDFC, Decimal(-10000), "sip:index", "investing", "sip"),
)


class Truth:
    """What happened: recurring postings plus daily everyday spending."""

    def __init__(self, until: dt.date = END, seed: int = 7) -> None:
        rng = random.Random(seed)  # noqa: S311 - synthetic data
        self.postings: list[tuple[dt.date, str, Decimal, str, str]] = []
        self.spend: list[SpendEntry] = []
        day = D(2025, 10, 1)
        while day <= until:
            for dom, account, amount, ref, _cls, _kind in RECURRING:
                if day.day == dom:
                    self.postings.append((day, account, amount, ref, "recurring"))
            if rng.random() < 0.7:
                cat, account = (GROCERY, HDFC) if rng.random() < 0.7 else (FUEL, SBI)
                amount = Decimal(rng.randrange(400, 1400))
                self.postings.append((day, account, -amount, cat, "spend"))
                self.spend.append(
                    SpendEntry(f"s{len(self.spend)}", day, cat, account, "liquid", amount)
                )
            if day.day == 12:
                amount = Decimal(rng.randrange(1500, 2500))
                self.postings.append((day, CASH, -amount, GROCERY, "spend"))
                self.spend.append(
                    SpendEntry(f"s{len(self.spend)}", day, GROCERY, CASH, "liquid", amount)
                )
            day += dt.timedelta(days=1)

    def balance(self, account: str, day: dt.date) -> Decimal:
        return OPENING[account] + sum(
            (p[2] for p in self.postings if p[1] == account and p[0] <= day), Decimal(0)
        )


class TruthAccounts:
    def __init__(self, truth: Truth) -> None:
        self.truth = truth
        self.hidden: set[str] = set()

    def accounts(self, person_id: uuid.UUID | None, as_of: dt.date) -> list[AccountState]:
        return [
            AccountState(
                id=a,
                name=NAMES[a],
                currency="INR",
                balance=self.truth.balance(a, as_of),
                as_of=as_of,
                reconciled_through=as_of,
                is_cash=a == CASH,
            )
            for a in OPENING
        ]

    def visible_ids(self, actor: object) -> set[str]:
        return set(OPENING) - self.hidden


class TruthItems:
    name = "fixture"
    available = True

    def __init__(self, extra: list[ExpectedItem] | None = None) -> None:
        self.extra = extra or []

    def items(
        self, as_of: dt.date, end: dt.date, accounts: list[AccountState]
    ) -> list[ExpectedItem]:
        out = list(self.extra)
        day = as_of + dt.timedelta(days=1)
        while day <= end:
            for dom, account, amount, ref, cls, kind in RECURRING:
                if day.day == dom:
                    value = abs(amount)
                    out.append(
                        ExpectedItem(
                            date=day,
                            account_id=account,
                            direction="in" if amount > 0 else "out",
                            amount=value,
                            source_kind=kind,
                            source_ref=ref,
                            label=ref,
                            commitment_class=cls,
                            is_salary=ref == "salary",
                            income_amount=value if amount > 0 else Decimal(0),
                            expense_amount=(
                                value if amount < 0 and cls != "investing" else Decimal(0)
                            ),
                        )
                    )
            day += dt.timedelta(days=1)
        return out


class TruthSpend:
    available = True

    def __init__(self, truth: Truth) -> None:
        self.truth = truth
        self.as_of: dt.date | None = None

    def entries(self, as_of: dt.date, months: int) -> list[SpendEntry]:
        return [e for e in self.truth.spend if e.date <= as_of]


class TruthActuals:
    def __init__(self, truth: Truth) -> None:
        self.truth = truth

    def total_balance(self, account_ids: list[str], day: dt.date) -> Decimal | None:
        return sum((self.truth.balance(a, day) for a in account_ids), Decimal(0))

    def closed(self, account_ids: list[str], day: dt.date) -> list[str]:
        return []

    def entries(
        self, account_ids: list[str], start: dt.date, end: dt.date
    ) -> list[ports.ActualEntry]:
        return []


def install(extra: list[ExpectedItem] | None = None) -> tuple[Truth, ports.Ports]:
    truth = Truth()
    installed = ports.Ports(
        accounts=TruthAccounts(truth),
        sources=[TruthItems(extra)],
        spend=TruthSpend(truth),
        actuals=TruthActuals(truth),
        alerts=fakes.FakeAlerts(),
    )
    ports.set_ports(installed)
    return truth, installed
