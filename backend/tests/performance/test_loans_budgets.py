"""T124: loans list under 1 s, calculators under 500 ms, SOA match proposals under 2 s."""

from __future__ import annotations

import time
from decimal import Decimal as D
from typing import Any

import pytest

from pfm.loans.application import calculators, loan_list, repayments, soa
from pfm.loans.domain.soa import SoaRowFact
from tests.integration.loans import conftest as loans_conftest
from tests.integration.loans.conftest import DAY

folks = loans_conftest.folks
bank = loans_conftest.bank
actor = loans_conftest.actor
audit = loans_conftest.audit
make_loan = loans_conftest.make_loan
pytestmark = [pytest.mark.performance, pytest.mark.django_db]


def timed(fn: Any) -> float:
    start = time.perf_counter()
    fn()
    return time.perf_counter() - start


def test_budgets(make_loan: Any, actor: Any, audit: Any, bank: dict[str, Any]) -> None:
    loan, account = make_loan()
    for i in range(9):
        make_loan(nickname=f"Loan {i}", last4=f"20{i:02d}")
    assert timed(lambda: loan_list.rows(actor)) < 1.0
    assert (
        timed(lambda: calculators.part_payment(loan, account, D("100000"), DAY(2026, 11, 30))) < 0.5
    )
    for m in range(1, 13):
        repayments.record_repayment(
            actor,
            audit,
            loan,
            account,
            repayments.PaymentInput(
                paid_on=DAY(2026, 11, min(m, 28)),
                amount=D("1000"),
                kind="interest_only",
                from_financial_account_id=bank["id"],
            ),
        )
    rows = [
        SoaRowFact(i, DAY(2026, 11, min(i, 28)), "interest_only", D(0), D("1000"), D(0), D("1000"))
        for i in range(1, 13)
    ]
    s = soa.import_soa(
        actor,
        audit,
        loan,
        account,
        period_start=DAY(2026, 4, 1),
        period_end=DAY(2026, 11, 30),
        opening=D("2295000"),
        closing=D("2295000"),
        rows=rows,
    )
    assert timed(lambda: soa.propose(actor, audit, s)) < 2.0
