"""T041-T043, T047-T049, T123: repayments, splits, charges, expected EMIs."""

from __future__ import annotations

from decimal import Decimal as D
from typing import Any

import pytest

from pfm.common.problems import Problem
from pfm.ledger.application import loan_port as ledger_port
from pfm.loans.application import charges, expected_emis, read_models, repayments
from pfm.loans.application.errors import InputsUnknown, LoanNotAllowed
from pfm.loans.application.repayments import ChargeInput, PaymentInput
from tests.integration.loans.conftest import DAY

pytestmark = pytest.mark.django_db


def pay(make: Any, bank: dict[str, Any], **kw: Any) -> PaymentInput:
    base: dict[str, Any] = {
        "paid_on": DAY(2026, 5, 5),
        "amount": D("32500.00"),
        "from_financial_account_id": bank["id"],
    }
    base.update(kw)
    return PaymentInput(**base)


def test_emi_splits_and_outstanding_falls_by_principal(
    make_loan: Any, actor: Any, audit: Any, bank: dict[str, Any]
) -> None:
    loan, account = make_loan()
    row = repayments.record_repayment(actor, audit, loan, account, pay(None, bank))
    assert (row.principal_amount, row.interest_amount) == (D("9550.00"), D("22950.00"))
    assert row.split_status == "derived"
    assert read_models.outstanding_on(loan, account, DAY(2026, 5, 5)) == D("2285450.00")
    # principal is never an expense: the only expense debit is the interest
    assert ledger_port.entry_info(row.entry_id).lines[0][2] > 0
    info = ledger_port.entry_info(row.entry_id)
    expense = ledger_port.expense_ledger_id()
    assert sum(a for acc, s, a in info.lines if acc == expense and s == "D") == D("22950.00")


def test_lender_figure_split_charges_and_untracked_payer(
    make_loan: Any, actor: Any, audit: Any, bank: dict[str, Any], folks: dict[str, Any]
) -> None:
    loan, account = make_loan()
    row = repayments.record_repayment(
        actor,
        audit,
        loan,
        account,
        pay(
            None,
            bank,
            amount=D("33500.00"),
            principal=D("9550.00"),
            interest=D("22950.00"),
            charges=[ChargeInput("late_fee", D("847.46"), D("152.54"))],
        ),
    )
    assert row.charges_amount == D("1000.00")
    assert charges.cost_summary(loan)["late_fee"] == "1000.00"
    third = repayments.record_repayment(
        actor,
        audit,
        loan,
        account,
        PaymentInput(
            paid_on=DAY(2026, 6, 5),
            amount=D("32500.00"),
            payer_untracked=True,
            payer_person_id=folks["friend"],
        ),
    )
    assert third.payer_untracked
    with pytest.raises(Problem):
        repayments.record_repayment(
            actor,
            audit,
            loan,
            account,
            PaymentInput(paid_on=DAY(2026, 7, 5), amount=D("1"), payer_untracked=True),
        )
    with pytest.raises(Problem):
        repayments.record_repayment(
            actor, audit, loan, account, PaymentInput(paid_on=DAY(2026, 7, 5), amount=D("5"))
        )
    with pytest.raises(Problem):
        repayments.record_repayment(
            actor, audit, loan, account, pay(None, bank, principal=D("1"), interest=D("1"))
        )


def test_unknown_inputs_need_lender_figure(
    make_loan: Any, actor: Any, audit: Any, bank: dict[str, Any]
) -> None:
    loan, account = make_loan(opening_outstanding=None, terms=None)
    with pytest.raises(InputsUnknown):
        repayments.record_repayment(actor, audit, loan, account, pay(None, bank))


def test_correct_split_supersedes_and_keeps_totals(
    make_loan: Any, actor: Any, audit: Any, bank: dict[str, Any]
) -> None:
    loan, account = make_loan()
    row = repayments.record_repayment(actor, audit, loan, account, pay(None, bank))
    new = repayments.correct_split(
        actor, audit, loan, account, row, principal=D("9500.00"), interest=D("23000.00")
    )
    assert new.supersedes_id == row.id
    assert [r.id for r in repayments.list_repayments(loan)] == [new.id]
    assert read_models.outstanding_on(loan, account, DAY(2026, 5, 5)) == D("2285500.00")
    with pytest.raises(Problem):
        repayments.correct_split(
            actor, audit, loan, account, row, principal=D("1"), interest=D("1")
        )
    with pytest.raises(Problem):
        repayments.correct_split(
            actor, audit, loan, account, new, principal=D("1"), interest=D("1")
        )
    verified = repayments.correct_split(
        actor,
        audit,
        loan,
        account,
        new,
        principal=D("9500.00"),
        interest=D("23000.00"),
        status="verified",
    )
    assert verified.split_status == "verified"


def test_expected_emi_paid_overdue_and_bounce(
    make_loan: Any, actor: Any, audit: Any, bank: dict[str, Any]
) -> None:
    import datetime as dt

    from pfm.common import clock as clock_module

    loan, account = make_loan()
    clock_module.set_clock(clock_module.FixedClock(dt.datetime(2027, 1, 20, 6, 30, tzinfo=dt.UTC)))
    items = expected_emis.list_for(loan)
    assert items[0].status == "overdue"
    assert expected_emis.publish_overdue(loan, account) == 2
    first = items[0].occurrence_date
    repayments.record_repayment(actor, audit, loan, account, pay(None, bank, paid_on=first))
    again = expected_emis.list_for(loan)
    assert again[0].status == "paid" and again[0].paid_on == first
    charges.record_charge(
        actor,
        audit,
        loan,
        account,
        kind="bounce",
        charged_on=again[1].occurrence_date,
        amount=D("500"),
        tax_amount=D("90"),
        from_financial_account_id=bank["id"],
    )
    assert expected_emis.list_for(loan)[1].status == "bounced"
    assert expected_emis.list_for(read_models_loan_without_item(loan)) == []


def read_models_loan_without_item(loan: Any) -> Any:
    from pfm.loans.infrastructure.models import Loan

    copy = Loan.objects.get(id=loan.id)
    copy.recurring_item_id = None
    return copy


def test_pre_emi_interest_only_and_existing_entry_split(
    make_loan: Any, actor: Any, audit: Any, bank: dict[str, Any], owner_client: Any
) -> None:
    from tests.integration.cards.conftest import tx

    loan, account = make_loan()
    row = repayments.record_repayment(
        actor, audit, loan, account, pay(None, bank, kind="interest_only", amount=D("5000.00"))
    )
    assert row.principal_amount == 0 and row.interest_amount == D("5000.00")
    entry = tx(
        owner_client, "expense", "2026-06-05", "32500.00", from_account_id=bank["ledger_account_id"]
    )
    entry_id = entry["id"] if "id" in entry else entry["entry_id"]
    import uuid

    split = repayments.record_repayment(
        actor,
        audit,
        loan,
        account,
        pay(None, bank, paid_on=DAY(2026, 6, 5), existing_entry_id=uuid.UUID(entry_id)),
    )
    assert split.principal_amount > 0
    assert (
        read_models.outstanding_on(loan, account, DAY(2026, 6, 5))
        == D("2295000.00") - split.principal_amount
    )


def test_closed_loan_refuses_payments(
    make_loan: Any, actor: Any, audit: Any, bank: dict[str, Any]
) -> None:
    from pfm.loans.application import lifecycle

    loan, account = make_loan(opening_outstanding=None, terms=None)
    lifecycle.close(actor, audit, loan, DAY(2026, 11, 30))
    with pytest.raises(LoanNotAllowed):
        repayments.record_repayment(
            actor,
            audit,
            loan,
            account,
            pay(None, bank, principal=D("1"), interest=D("1"), amount=D("2")),
        )
