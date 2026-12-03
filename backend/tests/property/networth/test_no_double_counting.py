"""T050: transfers, card payments, loan principal and investment purchases never reach income or
expense. Entries are generated from a seeded random source and posted for real."""

from __future__ import annotations

import datetime as dt
import random
from decimal import Decimal
from typing import Any

import pytest

from pfm.ledger.application import reporting_port as port
from pfm.ledger.infrastructure.models import LedgerAccount
from tests.support.networth import post_entry

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("seed", range(6))
def test_only_income_and_expense_accounts_reach_the_totals(
    seed: int, accounts: dict[str, Any]
) -> None:
    rnd = random.Random(seed)  # noqa: S311
    extra = {
        name: LedgerAccount.objects.create(code=f"X-{name}-{seed}", name=name, type=kind)
        for name, kind in (("loan", "liability"), ("fund", "asset"), ("wallet", "asset"))
    }
    income = expense = Decimal(0)
    for _ in range(40):
        day = dt.date(2026, 11, 1) + dt.timedelta(days=rnd.randrange(28))
        amount = Decimal(rnd.randrange(1, 500_000)) / 100
        kind = rnd.choice(
            ["income", "expense", "transfer", "card_payment", "principal", "purchase"]
        )
        text = str(amount)
        if kind == "income":
            post_entry(
                day, [(accounts["income"], "C", text), (accounts["hdfc"], "D", text)], kind="income"
            )
            income += amount
        elif kind == "expense":
            post_entry(day, [(accounts["expenses"], "D", text), (accounts["hdfc"], "C", text)])
            expense += amount
        elif kind == "transfer":
            post_entry(
                day, [(extra["wallet"], "D", text), (accounts["hdfc"], "C", text)], kind="transfer"
            )
        elif kind == "card_payment":
            post_entry(
                day,
                [(accounts["icici"], "D", text), (accounts["hdfc"], "C", text)],
                kind="transfer",
            )
        elif kind == "principal":
            post_entry(
                day, [(extra["loan"], "D", text), (accounts["hdfc"], "C", text)], kind="transfer"
            )
        else:
            post_entry(
                day, [(extra["fund"], "D", text), (accounts["hdfc"], "C", text)], kind="transfer"
            )
    rows = port.period_totals(dt.date(2026, 11, 1), dt.date(2026, 11, 30))
    assert sum((r.amount for r in rows if r.kind == "income"), Decimal(0)) == income
    assert sum((r.amount for r in rows if r.kind == "expense"), Decimal(0)) == expense
