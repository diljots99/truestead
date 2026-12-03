"""T027: loan creation, opening outstanding, Unknown, holders, number last four only."""

from __future__ import annotations

from decimal import Decimal as D
from typing import Any

import pytest

from pfm.loans.application import read_models
from pfm.loans.infrastructure.models import Loan, LoanTermVersion
from tests.integration.loans.conftest import DAY

pytestmark = pytest.mark.django_db


def test_register_posts_opening_balance_and_first_term(make_loan: Any) -> None:
    loan, account = make_loan()
    assert loan.kind == "personal" and account.type == "loan"
    figures = read_models.figures(loan, account, DAY(2026, 11, 30))
    assert figures.outstanding == D("2295000.00")
    assert figures.status == "Derived"
    assert LoanTermVersion.objects.filter(loan=loan).count() == 1
    assert account.last4 == "9876"
    assert loan.recurring_item_id is not None  # EMI item exists


def test_outstanding_unknown_is_not_zero(make_loan: Any) -> None:
    loan, account = make_loan(opening_outstanding=None, terms=None)
    figures = read_models.figures(loan, account, DAY(2026, 11, 30))
    assert figures.outstanding is None
    assert figures.status == "Unknown"
    assert figures.accrued_interest is None
    assert Loan.objects.count() == 1
