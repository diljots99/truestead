"""Loans as a net-worth contributor: taken is owed, given is owed to us, unknown stays unknown."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from pfm.common.networth_contract import Kind, Side, UnknownReason
from pfm.loans.application.networth_adapter import LoansContributor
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
