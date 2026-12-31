"""With every module registered, the dashboard counts debts and names only what it cannot track."""

from __future__ import annotations

from typing import Any

import pytest

from pfm.common import registry
from tests.integration.accounts.conftest import inr
from tests.integration.loans import conftest as loans_conftest

pytestmark = pytest.mark.django_db
audit = loans_conftest.audit
actor = loans_conftest.actor
bank = loans_conftest.bank
make_loan = loans_conftest.make_loan


def test_every_module_is_registered() -> None:
    assert [c.module for c in registry.contributors()] == [
        "accounts",
        "assets",
        "cards",
        "insurance",
        "investments",
        "loans",
        "properties",
    ]


def test_loans_reduce_net_worth_and_little_stays_untracked(
    api: Any, register: Any, make_loan: Any
) -> None:
    register(nickname="Second", opening_balance=inr("1000.00"))
    make_loan()
    body = api("").json()
    sheet = body["balance_sheet"]
    # 5,00,000 in the loan fixture's bank and 1,000 here, less 22,95,000 owed
    assert sheet["net_worth"]["amount"] == "-1794000.00"
    assert body["not_yet_tracked"] == ["Owed by companies"]
