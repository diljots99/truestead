"""Helpers for the F05 integration tests: post synthetic lines and look categories up."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from pfm.audit.application.services import SYSTEM
from pfm.common.money import Money
from pfm.identity.application.membership import actor_for
from pfm.ledger.application import transactions
from pfm.ledger.application.posting import PostingContext
from pfm.ledger.infrastructure.models import Category, JournalEntry
from tests.integration.accounts.conftest import folks, register  # noqa: F401 (fixtures)


@pytest.fixture
def poster(household: Any, accounts: dict[str, Any]) -> Any:
    owner = actor_for(household["owner"].pk)

    def post(
        desc: str, amount: str = "100.00", date: str = "2026-11-03", kind: str = "expense"
    ) -> JournalEntry:
        base = (
            {"from_account_id": accounts["hdfc"].id}
            if kind == "expense"
            else {"to_account_id": accounts["hdfc"].id}
        )
        return transactions.record(
            transactions.TransactionRequest(
                kind=kind,
                date=dt.date.fromisoformat(date),
                description=desc,
                amount=Money(amount),
                **base,
            ),
            owner,
            PostingContext(actor=SYSTEM),
        )

    return post


@pytest.fixture
def cat() -> Any:
    def by_ref(ref: str) -> Category:
        return Category.objects.get(template_ref=ref)

    return by_ref
