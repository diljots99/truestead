# ruff: noqa: F811
"""The real source adapters on a real household (T032)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest

from pfm.forecast.application import ports, runs
from pfm.forecast.infrastructure.adapters import (
    accounts,
    actuals,
    default_ports,
    ledger,
    networth,
    obligations,
)
from pfm.identity.application.membership import actor_for
from tests.integration.obligations.conftest import bank, folks, new_obligation, spend  # noqa: F401

pytestmark = pytest.mark.django_db
D = dt.date
TODAY = D(2026, 11, 30)


def states() -> list[Any]:
    return accounts.Accounts().accounts(None, TODAY)


def test_accounts_adapter(owner_client: Any, folks: Any, bank: Any, household: Any) -> None:
    found = states()
    assert [(a.name, a.balance, a.currency) for a in found] == [
        ("HDFC Savings", Decimal("500000.00"), "INR")
    ]
    assert found[0].legal_share == 1 and found[0].responsibility_share == 1
    assert found[0].rate_to_inr == 1 and found[0].is_cash is False
    assert accounts.Accounts().visible_ids(actor_for(household["owner"].pk)) == {bank["id"]}
    solo = accounts.Accounts().accounts(folks["spouse"], TODAY)
    assert solo[0].legal_share == 0 and solo[0].responsibility_share == 0
    mine = accounts.Accounts().accounts(folks["owner"], TODAY)
    assert mine[0].legal_share == 1


def test_obligations_adapter(owner_client: Any, folks: Any, bank: Any) -> None:
    new_obligation(owner_client, folks, "City Power", terms={"paying_account_id": bank["id"]})
    new_obligation(owner_client, folks, "No account")
    new_obligation(
        owner_client,
        folks,
        "Water",
        terms={"paying_account_id": bank["id"], "amount_is_fixed": False, "amount": None},
    )
    new_obligation(
        owner_client,
        folks,
        "Insurance",
        terms={
            "paying_account_id": bank["id"],
            "schedule_kind": "yearly",
            "anchor_date": "2026-12-15",
        },
    )
    new_obligation(
        owner_client,
        folks,
        "Bi-monthly",
        terms={
            "paying_account_id": bank["id"],
            "schedule_kind": "every_n_months",
            "interval_n": 2,
            "anchor_date": "2026-12-20",
        },
    )
    items = obligations.Obligations().items(TODAY, D(2027, 3, 1), states())
    names = {i.label for i in items}
    assert "City Power" in names and "No account" not in names
    power = next(i for i in items if i.label == "City Power")
    assert power.amount == Decimal("1200.00") and power.direction == "out"
    assert power.account_id == bank["id"] and power.source_kind == "obligation"
    assert power.period_months == 1
    assert next(i for i in items if i.label == "Insurance").period_months == 12
    assert next(i for i in items if i.label == "Bi-monthly").period_months == 2
    assert obligations.Obligations().items(TODAY, D(2027, 3, 1), []) == []


def test_ledger_income_adapter(owner_client: Any, folks: Any, bank: Any, household: Any) -> None:
    write = ledger.LedgerWrite()
    item_id = write.create_recurring_income("Salary", bank["id"], Decimal("90000"), 28, TODAY)
    assert uuid.UUID(item_id)
    found = ledger.LedgerIncome().items(TODAY, D(2027, 2, 28), states())
    assert found and all(i.direction == "in" and i.account_id == bank["id"] for i in found)
    assert found[0].is_salary is True and found[0].amount == Decimal("90000.00")
    assert found[0].source_ref == f"recurring:{item_id}"


def test_net_worth_adapter(owner_client: Any, folks: Any, bank: Any) -> None:
    worth = networth.Worth()
    assert worth.net_worth(TODAY) == Decimal("500000.00")
    assert worth.savings_ytd(TODAY) is not None
    assert worth.loan_outstanding(TODAY) is None


def test_actuals_adapter(owner_client: Any, folks: Any, bank: Any) -> None:
    spend(owner_client, bank, "2026-11-20", "250.00", "Groceries")
    real = actuals.Actuals()
    assert real.total_balance([bank["id"]], TODAY) == Decimal("499750.00")
    assert real.total_balance([str(uuid.uuid4())], TODAY) is None
    assert real.closed([bank["id"], str(uuid.UUID(int=5))], TODAY) == [str(uuid.UUID(int=5))]
    rows = real.entries([bank["id"], str(uuid.UUID(int=5))], D(2026, 11, 1), TODAY)
    assert [(r.direction, r.amount, r.label) for r in rows] == [
        ("out", Decimal("250.00"), "Groceries")
    ]
    assert real.entries([bank["id"]], D(2026, 12, 1), D(2026, 12, 2)) == []


def test_the_default_ports_run_a_real_forecast(owner_client: Any, folks: Any, bank: Any) -> None:
    ports.set_ports(None)
    new_obligation(owner_client, folks, "City Power", terms={"paying_account_id": bank["id"]})
    composed = default_ports()
    assert isinstance(composed.spend, ports.NullSpend)
    run = runs.compute("manual")
    assert run.role == "current"
    result = runs.replay(run)
    assert any(i.label == "City Power" for i in result.items)
    assert runs.matches(run)
