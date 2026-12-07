"""T018: `snapshot.build()` ages loans at three months, passes unknowns through with reasons,
carries the responsibility share, switches the legal view and survives a failing port."""

from __future__ import annotations

import dataclasses
import datetime as dt
import uuid
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest

from pfm.identity.application.membership import Actor
from pfm.optimizer.application import ports as ports_mod
from pfm.optimizer.application import snapshot
from pfm.optimizer.application.ports import LoanBookResult, Ports
from pfm.optimizer.domain.model import (
    DebtHealth,
    Dues,
    Emergency,
    Forecast,
    Liquidity,
    LoanState,
    Tax,
)
from pfm.optimizer.infrastructure.fallbacks import ComputedEmergencyTarget, NoGrowthRates
from tests.unit.optimizer import fakes as f

D = Decimal
ACTOR = Actor(1, "owner", uuid.UUID(f.PERSON))
AS_OF = f.AS_OF


class Book:
    def __init__(self, loans: list[LoanState]) -> None:
        self.loans_ = loans
        self.legal: list[bool] = []

    def loans(self, actor: Actor, as_of: dt.date, legal_view: bool) -> LoanBookResult:
        self.legal.append(legal_view)
        return LoanBookResult(self.loans_, ["A note."])

    def prepayments(self, actor: Actor, loan_id: str, since: dt.date) -> None:
        return None


class Cards:
    def loans(self, actor: Actor, as_of: dt.date) -> LoanBookResult:
        return LoanBookResult([], [])


class Liq:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail

    def liquidity(self, actor: Actor, as_of: dt.date, ids: tuple[str, ...]) -> Liquidity:
        if self.fail:
            raise RuntimeError("source down")
        return Liquidity(D("100"), D("0"))


class Dues_:
    def dues(self, actor: Actor, as_of: dt.date) -> Dues:
        return Dues(D("5"))


class Fc:
    def forecast(self, actor: Actor, as_of: dt.date, ids: tuple[str, ...]) -> Forecast:
        return Forecast("unchecked", reason="No forecast.")


class Health:
    def health(self, actor: Actor, as_of: dt.date) -> DebtHealth:
        return DebtHealth("unavailable", reason="No score.")


class NoTax:
    owns_inputs = False

    def tax(self, as_of: dt.date) -> Tax:
        return Tax()


class Remind:
    def create(self, plan_id: uuid.UUID, label: str, amount: Decimal, start: dt.date) -> str:
        return "r"

    def cancel(self, reminder_id: str) -> None:
        return None


def install(loans: list[LoanState], *, fail_liquidity: bool = False) -> Book:
    book = Book(loans)
    ports_mod.set_ports(
        Ports(
            simulator=f.LoanSimulator(),
            loan_book=book,
            cards=Cards(),
            emergency=ComputedEmergencyTarget(),
            growth=NoGrowthRates(),
            liquidity=Liq(fail_liquidity),
            dues=Dues_(),
            forecast=Fc(),
            health=Health(),
            tax=NoTax(),
            reminders=Remind(),
        )
    )
    return book


@pytest.fixture(autouse=True)
def _reset() -> Iterator[None]:
    yield
    ports_mod.set_ports(None)


def loan(reconciled: dt.date | None, **kw: Any) -> LoanState:
    return dataclasses.replace(
        f.make_loan("a", "100000", "10", 12), last_reconciled_on=reconciled, **kw
    )


@pytest.mark.parametrize(
    ("days_ago", "expected"),
    [(0, "current"), (92, "current"), (93, "stale"), (None, "stale")],
)
def test_a_loan_is_stale_after_three_months(days_ago: int | None, expected: str) -> None:
    reconciled = None if days_ago is None else AS_OF - dt.timedelta(days=days_ago)
    install([loan(reconciled)])
    assert snapshot.build(ACTOR, as_of=AS_OF).loans[0].data_status == expected


def test_unknown_stays_unknown_and_the_share_is_kept() -> None:
    install([loan(AS_OF, data_status="unknown", responsibility_share=D("0.5"))])
    built = snapshot.build(ACTOR, as_of=AS_OF)
    assert built.loans[0].data_status == "unknown"
    assert built.loans[0].responsibility_share == D("0.5")


def test_unknown_tax_is_not_invented() -> None:
    install([loan(AS_OF)])
    built = snapshot.build(ACTOR, as_of=AS_OF)
    assert built.tax.source == "unknown" and built.tax.persons == ()
    assert built.alternative_default is None
    assert built.debt_health.status == "unavailable"


def test_the_legal_view_switch_reaches_the_loan_book() -> None:
    book = install([loan(AS_OF)])
    snapshot.build(ACTOR, as_of=AS_OF)
    snapshot.build(ACTOR, as_of=AS_OF, legal_view=True)
    assert book.legal == [False, True]


def test_a_failing_port_becomes_a_note_and_an_unknown() -> None:
    install([loan(AS_OF)], fail_liquidity=True)
    built = snapshot.build(ACTOR, as_of=AS_OF)
    assert built.liquidity.available_now is None and built.liquidity.status == "unavailable"
    assert any("Money available is not available right now (source down)" in n for n in built.notes)
    assert "A note." in built.notes


def test_the_emergency_target_follows_the_emis() -> None:
    install([loan(AS_OF)])
    built = snapshot.build(ACTOR, as_of=AS_OF)
    assert built.emergency.amount == built.loans[0].emi * 6
    assert built.emergency == Emergency(
        built.loans[0].emi * 6, 6, "computed", True, built.emergency.reason
    )
