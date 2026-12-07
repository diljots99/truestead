"""T105: the claim templates post balanced entries and the insurer receivable nets to zero."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from pfm.audit.application.services import SYSTEM
from pfm.common.money import Money
from pfm.ledger.application import investments_port
from pfm.ledger.application.queries import account_balance
from pfm.ledger.infrastructure import repositories
from pfm.ledger.infrastructure.models import JournalEntry, JournalLine


def money(value: str) -> Money:
    return Money(Decimal(value), "INR")


def test_system_account_exists(household: Any) -> None:
    account = repositories.system_account("SYS-INSURER-RECEIVABLE")
    assert account.type == "asset" and account.name == "Receivables from insurers"


def test_claim_cycle_nets_receivable_to_zero(household: Any) -> None:
    ctx = investments_port.derived_context(SYSTEM, "claim test")
    day = dt.date(2026, 11, 1)
    expense = repositories.system_account("SYS-HOUSEHOLD-EXPENSES")
    uncategorised = repositories.system_account("SYS-UNCAT-INCOME")
    receivable = repositories.system_account("SYS-INSURER-RECEIVABLE")
    filed = investments_port.post_event(
        "claim_receivable",
        on=day,
        description="Claim filed",
        ctx=ctx,
        amount=money("62000"),
        receivable=receivable.id,
        expense_account=expense.id,
    )
    assert account_balance(receivable).amount == Decimal("62000.0000")
    investments_port.post_event(
        "claim_settlement",
        on=day,
        description="Claim settled",
        ctx=ctx,
        amount=money("55500"),
        credit_account=uncategorised.id,
        receivable=receivable.id,
    )
    investments_port.post_event(
        "claim_writeback",
        on=day,
        description="Claim written back",
        ctx=ctx,
        amount=money("6500"),
        expense_account=expense.id,
        receivable=receivable.id,
    )
    assert account_balance(receivable).amount == Decimal("0.0000")
    for entry in JournalEntry.objects.filter(id=filed):
        debits = sum(line.amount for line in JournalLine.objects.filter(entry=entry, side="D"))
        credits = sum(line.amount for line in JournalLine.objects.filter(entry=entry, side="C"))
        assert debits == credits == Decimal("62000")
