"""The optimizer reads each loan's terms, repayments and balances once per request."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.common import memo
from pfm.ledger.application import accounts_port, reporting_port
from pfm.loans.application.register import TermInput
from tests.integration.cards.conftest import make_card
from tests.support.volume_transfers import seed_spending

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def household_with_debts(
    owner_client: APIClient, make_loan: Any, bank: dict[str, Any], folks: dict[str, Any]
) -> None:
    for n in range(4):
        make_loan(
            nickname=f"Loan {n}",
            last4=f"11{n}1",
            terms=TermInput(
                dt.date(2026, 4, 1), fixed_rate=D("10"), emi_amount=D("15000.00"), tenure_months=60
            ),
            opening_outstanding=D("500000.00"),
            sanctioned_amount=D("600000.00"),
        )
    seed_spending(make_card(owner_client, folks, "Card", "2010")["ledger_account_id"], 400)
    seed_spending(bank["ledger_account_id"], 400, label="bank")


def test_capacity_and_loan_costs_stay_within_their_query_budget(
    owner_client: APIClient, household_with_debts: None, django_assert_max_num_queries: Any
) -> None:
    # 4 loans: capacity used to cost 254 queries and loan-costs 212
    with django_assert_max_num_queries(215):
        capacity = owner_client.get("/api/v1/optimizer/capacity")
    with django_assert_max_num_queries(175):
        costs = owner_client.get("/api/v1/optimizer/loan-costs")
    assert capacity.status_code == 200 and costs.status_code == 200
    assert len(costs.json()["loan_costs"]) == 4


def test_the_memo_answers_a_repeat_once_and_only_inside_its_scope() -> None:
    calls: list[int] = []

    def compute() -> int:
        calls.append(1)
        return len(calls)

    assert memo.cached("k", compute) == 1 and memo.cached("k", compute) == 2  # no scope: no cache
    calls.clear()
    with memo.read_scope():
        assert [
            memo.cached("k", compute),
            memo.cached("k", compute),
            memo.cached("j", compute),
        ] == [
            1,
            1,
            2,
        ]
    assert memo.cached("k", compute) == 3  # the scope's answers did not outlive it


def test_balances_inside_a_scope_are_read_once_and_match_the_plain_read(
    household_with_debts: None, bank: dict[str, Any], django_assert_num_queries: Any
) -> None:
    ledger_id = uuid.UUID(bank["ledger_account_id"])
    plain = accounts_port.balances([ledger_id], dt.date(2026, 11, 30))
    with memo.read_scope():
        first = accounts_port.balances([ledger_id], dt.date(2026, 11, 30))
        with django_assert_num_queries(0):
            again = accounts_port.balances([ledger_id], dt.date(2026, 11, 30))
        again.clear()  # a caller's change never reaches the memo
        assert accounts_port.balances([ledger_id], dt.date(2026, 11, 30)) == first
    assert first == plain


def test_a_balance_series_equals_one_balance_per_day(
    household_with_debts: None, bank: dict[str, Any]
) -> None:
    ledger_id = uuid.UUID(bank["ledger_account_id"])
    days = [dt.date(2024, 1, 1), dt.date(2025, 6, 30), dt.date(2026, 11, 30)]
    series = accounts_port.balance_series(ledger_id, days)
    for day in days:
        assert series[day] == accounts_port.balances([ledger_id], day)[ledger_id]


def test_the_uncategorised_count_counts_lines_without_a_tag(household_with_debts: None) -> None:
    on = dt.date(2026, 11, 30)
    untagged = reporting_port.uncategorised_line_count(on)
    assert untagged >= 800  # the seeded spending is untagged
    assert reporting_port.uncategorised_line_count(dt.date(2000, 1, 1)) == 0
