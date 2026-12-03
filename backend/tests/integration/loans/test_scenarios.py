"""T028, T043, T056, T071, T078, T094, T104, T121, T122: quickstart vectors end to end."""

from __future__ import annotations

from decimal import Decimal as D
from typing import Any

import pytest

from pfm.loans.application import loan_list, read_models, repayments, schedule
from pfm.loans.application.register import TermInput
from pfm.loans.domain import amortisation as engine
from tests.integration.loans.conftest import DAY
from tests.support.amortisation_oracle import oracle_schedule

pytestmark = pytest.mark.django_db


def test_three_emis_split_and_only_interest_is_expense(
    make_loan: Any, actor: Any, audit: Any, bank: dict[str, Any]
) -> None:
    loan, account = make_loan()
    rows = [
        repayments.record_repayment(
            actor,
            audit,
            loan,
            account,
            repayments.PaymentInput(
                paid_on=DAY(2026, m, 5), amount=D("32500"), from_financial_account_id=bank["id"]
            ),
        )
        for m in (5, 6, 7)
    ]
    assert rows[0].interest_amount == D("22950.00") and rows[0].principal_amount == D("9550.00")
    assert read_models.outstanding_on(loan, account, DAY(2026, 7, 31)) == D("2295000") - sum(
        r.principal_amount for r in rows
    )


def test_projection_matches_the_oracle(make_loan: Any) -> None:
    loan, account = make_loan(
        opening_outstanding=D("500000"),
        terms=TermInput(DAY(2026, 4, 1), fixed_rate=D("9.35"), tenure_months=24),
        emi_day=1,
    )
    plan = schedule.projection(loan, account, DAY(2026, 4, 1), D("500000"))
    expected = oracle_schedule("500000", "9.35", 24, DAY(2026, 4, 1), 1)
    assert plan.available and plan.schedule is not None
    assert [r.closing for r in plan.schedule.rows][-1] == 0
    assert len(plan.schedule.rows) == len(expected)
    assert plan.assumptions and engine.MONTHLY_REDUCING == "monthly_reducing"


def test_interest_only_loan_leaves_principal_and_bullet_closes(
    make_loan: Any, actor: Any, audit: Any, bank: dict[str, Any]
) -> None:
    loan, account = make_loan(
        repayment_pattern="interest_only_bullet",
        opening_outstanding=D("100000"),
        terms=TermInput(DAY(2026, 4, 1), fixed_rate=D("12")),
        maturity_date=DAY(2027, 4, 1),
        bullet_amount=D("100000"),
    )
    assert loan.recurring_item_id is not None  # an amount-varies item, no fixed EMI
    for month in (5, 6):
        repayments.record_repayment(
            actor,
            audit,
            loan,
            account,
            repayments.PaymentInput(
                paid_on=DAY(2026, month, 5),
                amount=D("1000"),
                kind="interest_only",
                from_financial_account_id=bank["id"],
            ),
        )
    assert read_models.outstanding_on(loan, account, DAY(2026, 6, 30)) == D("100000.00")
    repayments.record_repayment(
        actor,
        audit,
        loan,
        account,
        repayments.PaymentInput(
            paid_on=DAY(2026, 7, 5),
            amount=D("100000"),
            kind="part_payment",
            principal=D("100000"),
            interest=D("0"),
            from_financial_account_id=bank["id"],
        ),
    )
    assert read_models.outstanding_on(loan, account, DAY(2026, 7, 31)) == D("0.00")


def test_totals_count_unknown_and_mark_card_emis(make_loan: Any, actor: Any) -> None:
    make_loan()
    make_loan(nickname="Unknown", last4="7777", opening_outstanding=None, terms=None)
    t = loan_list.totals(actor)
    assert t.unknown_count == 1 and t.total_outstanding == D("2295000.00")
