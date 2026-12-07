"""Fixtures for asset tests: a household with a bank account and purchase-making helpers."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from pfm.audit.application.services import AuditActor
from pfm.common.money import Money
from pfm.identity.application.membership import Actor, actor_for
from pfm.ledger.application import transactions
from pfm.ledger.application.posting import PostingContext
from pfm.ledger.infrastructure.models import JournalEntry, JournalLine, LedgerAccount

D = Decimal


@pytest.fixture
def actor(household: Any) -> Actor:
    return actor_for(household["owner"].pk)


@pytest.fixture
def audit(household: Any) -> AuditActor:
    return AuditActor("user", str(household["owner"].pk), "api", "")


@pytest.fixture
def bank(household: Any) -> LedgerAccount:
    return LedgerAccount.objects.create(code="BANK-1", name="HDFC Savings", type="asset")


@pytest.fixture
def spend(household: Any, bank: LedgerAccount, actor: Actor, audit: AuditActor) -> Any:
    """Post an expense and return (entry, expense line)."""

    def go(
        amount: str, on: str = "2026-11-10", description: str = "Croma Washing machine", **kw: Any
    ) -> tuple[JournalEntry, JournalLine]:
        entry = transactions.record(
            transactions.TransactionRequest(
                kind="expense",
                date=dt.date.fromisoformat(on),
                description=description,
                amount=Money(amount),
                from_account_id=bank.id,
                **kw,
            ),
            actor,
            PostingContext(actor=audit),
        )
        line = JournalLine.objects.get(entry=entry, side="D")
        return entry, line

    return go
