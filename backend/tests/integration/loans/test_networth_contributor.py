"""Loans as a net-worth contributor: taken is owed, given is owed to us, unknown stays unknown."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from pfm.accounts.infrastructure.models import FinancialAccount
from pfm.common.networth_contract import Kind, Side, UnknownReason
from pfm.ledger.application import reporting_port
from pfm.loans.application.networth_adapter import LoansContributor
from pfm.loans.infrastructure.models import Loan
from tests.integration.loans.conftest import DAY

pytestmark = pytest.mark.django_db
ON = DAY(2026, 11, 30)


def items(day: Any = ON, who: Any = None) -> list[Any]:
    return LoansContributor().positions([day], None, who)[day]


def test_outstanding_is_a_liability_split_across_holders(make_loan: Any) -> None:
    loan, _ = make_loan()
    (item,) = items()
    assert (item.side, item.kind, item.value_inr) == (
        Side.LIABILITY,
        Kind.PERSONAL_LOAN,
        Decimal("2295000.00"),
    )
    assert item.fix_link == f"/loans/{loan.id}"
    assert sum(s.legal_inr for s in item.shares) == item.value_inr
    assert items(DAY(2026, 3, 31)) == []  # before the loan existed


def test_no_opening_balance_is_unknown_never_zero(make_loan: Any) -> None:
    make_loan(opening_outstanding=None, terms=None, kind="vehicle")
    (item,) = items()
    assert item.kind is Kind.VEHICLE_LOAN
    assert item.value_inr is None
    assert item.unknown_reason is UnknownReason.UNKNOWN_OUTSTANDING


def test_money_lent_is_an_asset(make_loan: Any, folks: dict[str, Any]) -> None:
    make_loan(
        kind="private_given",
        nickname="To Ravi",
        lender_institution_code=None,
        lender_person_id=folks["spouse"],
        opening_outstanding=Decimal("5000.00"),
        terms=None,
    )
    (item,) = items()
    assert (item.side, item.kind, item.value_inr) == (
        Side.ASSET,
        Kind.RECEIVABLE_PERSON,
        Decimal("5000.00"),
    )
    assert items(who=folks["spouse"]) == []
    assert Kind.HOME_LOAN in LoansContributor().coverage().kinds


def test_closed_without_a_basis_and_paid_off_loans_are_not_listed(make_loan: Any) -> None:
    gone, _ = make_loan(nickname="Gone", last4="1111", opening_outstanding=None, terms=None)
    Loan.objects.filter(id=gone.id).update(lifecycle=Loan.Lifecycle.CLOSED)
    _, paid = make_loan(nickname="Paid", last4="2222", opening_outstanding=None, terms=None)
    FinancialAccount.objects.filter(id=paid.id).update(opening_balance_known=True)
    assert items() == []


def test_overpaid_and_foreign_loans(make_loan: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    _, account = make_loan()

    def overpaid(ids: Any, dates: Any) -> dict[Any, Decimal]:
        return {(i, d): Decimal("-10.00") for i in ids for d in dates}

    monkeypatch.setattr(reporting_port, "balances_as_of_many", overpaid)
    (item,) = items()
    assert (item.side, item.kind, item.value_inr) == (
        Side.ASSET,
        Kind.OTHER_ASSET,
        Decimal("10.00"),
    )
    FinancialAccount.objects.filter(id=account.id).update(currency="USD")
    (item,) = items()
    assert item.unknown_reason is UnknownReason.NO_EXCHANGE_RATE
