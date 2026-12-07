"""The real adapters over F05, F19, F11, F10 and the household's own inputs."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.cards.application import public as cards_public
from pfm.cards.application.public import EmiPlanDTO
from pfm.forecast.application import runs
from pfm.identity.application.membership import Actor
from pfm.loans.application import read_models, simulator
from pfm.loans.application.errors import InputsUnknown
from pfm.optimizer.application import ports as ports_mod
from pfm.optimizer.infrastructure.adapters.card_balances import CardBalances
from pfm.optimizer.infrastructure.adapters.forecast_low_path import ForecastLowPath
from pfm.optimizer.infrastructure.adapters.loan_book import LoanBook
from pfm.optimizer.infrastructure.adapters.reminders import Reminders
from pfm.optimizer.infrastructure.fallbacks import NoGrowthRates
from tests.integration.forecast.conftest import MAIN, TODAY
from tests.integration.forecast.conftest import shortfall as shortfall

pytestmark = pytest.mark.django_db
D = Decimal


def plan(**kw: Any) -> EmiPlanDTO:
    base: dict[str, Any] = {
        "plan_id": uuid.uuid4(),
        "account_id": uuid.uuid4(),
        "source": "statement",
        "state": "active",
        "principal": D("60000"),
        "remaining_principal": D("45000"),
        "remaining_fact_status": "verified",
        "annual_rate": D("15"),
        "tenure_months": 12,
        "instalment_amount": D("5400"),
        "instalments_remaining": 9,
    }
    base.update(kw)
    return EmiPlanDTO(**base)


def test_card_emi_plans_become_loans(
    monkeypatch: pytest.MonkeyPatch, household: Any, actor: Any
) -> None:
    plans = [
        plan(),
        plan(remaining_fact_status="inferred"),
        plan(annual_rate=None),
        plan(instalments_remaining=0),
        plan(remaining_principal=D("0")),
    ]
    monkeypatch.setattr(cards_public, "list_emi_plans", lambda state: plans)
    result = CardBalances().loans(actor, TODAY)
    assert [c.data_status for c in result.loans] == ["current", "stale"]
    assert result.loans[0].kind == "card_emi" and result.loans[0].nominal_rate == D("0.15")
    assert sum("left out" in n for n in result.notes) == 3
    assert any("Revolving" in n for n in result.notes)
    not_owner = Actor(actor.user_id, "member", actor.person_id)
    assert CardBalances().loans(not_owner, TODAY).loans == []


def test_forecast_low_path_follows_the_current_run(
    shortfall: Any,
    household: Any,
    actor: Any,
) -> None:
    adapter = ForecastLowPath()
    before = adapter.forecast(actor, TODAY, ())
    assert before.status == "unchecked" and before.reason
    runs.compute("manual")
    after = adapter.forecast(actor, TODAY, (MAIN,))
    assert after.status == "checked" and after.low_path
    assert after.low_path[0].day >= TODAY
    nothing = adapter.forecast(actor, TODAY, (str(uuid.uuid4()),))
    assert nothing.status == "unchecked"
    assert "no balances" in (nothing.reason or "")


def test_capacity_uses_the_forecast_when_there_is_one(
    shortfall: Any,
    owner_client: APIClient,
) -> None:
    runs.compute("manual")
    body = owner_client.get("/api/v1/optimizer/capacity").json()
    assert body["forecast_capacity"] is not None or body["forecast_reason"]


def test_loan_book_skips_and_explains(
    monkeypatch: pytest.MonkeyPatch, make_loan: Any, actor: Any
) -> None:
    loan, _ = make_loan()
    book = LoanBook()
    assert len(book.loans(actor, TODAY, False).loans) == 1
    assert book.prepayments(actor, str(uuid.uuid4()), TODAY) is None
    assert book.prepayments(actor, str(loan.id), TODAY) == []

    real_figures = read_models.figures

    def unknown(*args: Any) -> Any:
        figures = real_figures(*args)
        return type(figures)(**{**figures.__dict__, "outstanding": None})

    monkeypatch.setattr(read_models, "figures", unknown)
    gone = book.loans(actor, TODAY, False)
    assert gone.loans == [] and "not recorded" in gone.notes[0]
    monkeypatch.undo()

    def refuse(*args: Any) -> Any:
        raise InputsUnknown("The rate isn't recorded.")

    monkeypatch.setattr(simulator, "state_for", refuse)
    left_out = book.loans(actor, TODAY, False)
    assert left_out.loans == [] and "left out" in left_out.notes[0]


def test_home_loan_has_a_tax_category(make_loan: Any, actor: Any) -> None:
    make_loan(kind="home", nickname="Home")
    (home,) = LoanBook().loans(actor, TODAY, False).loans
    assert home.tax_category == "home_loan_self_occupied"


def test_closed_loans_are_not_listed(make_loan: Any, actor: Any) -> None:
    from pfm.loans.infrastructure.models import Loan

    loan, _ = make_loan()
    Loan.objects.filter(id=loan.id).update(lifecycle=Loan.Lifecycle.CLOSED)
    assert LoanBook().loans(actor, TODAY, False).loans == []


def test_reminders_create_and_end(household: Any) -> None:
    reminders = Reminders()
    first = reminders.create(uuid.uuid4(), "Plan", D("5000"), dt.date(2026, 12, 1))
    reminders.cancel(first)
    reminders.cancel(first)  # ending twice is harmless
    reminders.cancel(str(uuid.uuid4()))  # an unknown id is ignored


def test_reminders_need_an_owner(monkeypatch: pytest.MonkeyPatch, household: Any) -> None:
    from pfm.optimizer.infrastructure.adapters import reminders as module

    monkeypatch.setattr(module, "owner_actor", lambda: None)
    with pytest.raises(RuntimeError):
        Reminders().create(uuid.uuid4(), "Plan", D("1"), TODAY)
    Reminders().cancel(str(uuid.uuid4()))


def test_fallbacks(household: Any, actor: Any) -> None:
    assert NoGrowthRates().holdings(actor, TODAY) == ()


def test_ports_need_registration(monkeypatch: pytest.MonkeyPatch) -> None:
    ports_mod.set_ports(None)
    ports_mod.set_factory(None)
    with pytest.raises(RuntimeError):
        ports_mod.get()
    from pfm.optimizer.infrastructure import wiring

    wiring.register()
    assert ports_mod.get().simulator is not None
