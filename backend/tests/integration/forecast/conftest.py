"""Forecast integration fixtures: fake source ports over the real database and API."""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest

from pfm.forecast.application import ports
from pfm.forecast.domain.model import AccountState, ExpectedItem
from tests.support import forecast_builders as b
from tests.support import forecast_fakes as fakes

TODAY = dt.date(2026, 11, 30)
MAIN = str(uuid.UUID(int=1))
SECOND = str(uuid.UUID(int=2))


@pytest.fixture(autouse=True)
def _reset_ports() -> Iterator[None]:
    yield
    ports.set_ports(None)


def account(account_id: str, balance: int, **kw: Any) -> AccountState:
    return b.acct(account_id, balance, as_of=TODAY, reconciled_through=TODAY, **kw)


def planned(day: dt.date, account_id: str, direction: str, amount: int, ref: str) -> ExpectedItem:
    return b.item(
        day,
        account_id,
        direction,
        amount,
        source_ref=ref,
        source_kind="obligation" if direction == "out" else "recurring",
    )


@pytest.fixture
def shortfall(household: Any) -> Any:
    """Main account 50,000; a 70,000 rent on 10 Dec and a 40,000 credit on 25 Dec."""
    items = [
        planned(dt.date(2026, 12, 10), MAIN, "out", 70000, "obligation:rent"),
        planned(dt.date(2026, 12, 25), MAIN, "in", 40000, "recurring:pay"),
    ]
    installed = fakes.install(
        [account(MAIN, 50000, name="Main"), account(SECOND, 90000, name="Savings")],
        items,
        alerts=fakes.FakeAlerts(),
        actuals=fakes.FakeActuals(),
        worth=fakes.FakeWorth(Decimal(500000), Decimal(20000), Decimal(100000)),
    )
    return installed
