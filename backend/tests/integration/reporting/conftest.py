"""Reporting integration fixtures: a household with two bank accounts and real postings."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from pfm.audit.application.services import AuditActor
from pfm.common.money import Money
from pfm.identity.application.membership import actor_for
from pfm.ledger.application import transactions
from pfm.ledger.application.posting import PostingContext
from pfm.ledger.infrastructure.models import LedgerAccount
from tests.integration.accounts.conftest import folks, inr, pair, payload, post, register  # noqa: F401

d = dt.date


@pytest.fixture
def actor(household: Any) -> Any:
    return actor_for(household["owner"].pk)


@pytest.fixture
def ctx(household: Any) -> PostingContext:
    return PostingContext(actor=AuditActor("user", str(household["owner"].pk), "api", ""))


@pytest.fixture
def book(actor: Any, ctx: PostingContext, pair: dict[str, Any]) -> dict[str, Any]:  # noqa: F811
    """HDFC 50,000 and SBI 1,000 opening on 1 Apr 2026; then November activity (hand-computed)."""
    out = LedgerAccount.objects.get(id=pair["out"])
    other = LedgerAccount.objects.get(id=pair["in"])

    def go(kind: str, day: dt.date, amount: str, **kw: Any) -> Any:
        return transactions.record(
            transactions.TransactionRequest(
                kind=kind, date=day, description=kind, amount=Money(Decimal(amount)), **kw
            ),
            actor,
            ctx,
        )

    go("income", d(2026, 11, 5), "100000", to_account_id=out.id)
    go("expense", d(2026, 11, 10), "12000", from_account_id=out.id)
    go("expense", d(2026, 11, 20), "2000", from_account_id=other.id)
    go("transfer", d(2026, 11, 22), "5000", from_account_id=out.id, to_account_id=other.id)
    return {"out": out, "in": other, "go": go}
