"""Fixtures for asset tests: a household with a bank account and purchase-making helpers."""

from __future__ import annotations

import datetime as dt
import itertools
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


_keys = itertools.count(1)


class Api:
    """A thin wrapper over the owner's API client with idempotency keys and JSON helpers."""

    def __init__(self, client: Any) -> None:
        self.client = client

    def post(self, url: str, body: dict[str, Any] | None = None) -> Any:
        return self.client.post(
            f"/api/v1{url}",
            body or {},
            format="json",
            HTTP_IDEMPOTENCY_KEY=f"asset-key-{next(_keys):010d}",
        )

    def get(self, url: str, **params: Any) -> Any:
        return self.client.get(f"/api/v1{url}", params)

    def patch(self, url: str, body: dict[str, Any]) -> Any:
        return self.client.patch(f"/api/v1{url}", body, format="json")

    def put(self, url: str, body: dict[str, Any]) -> Any:
        return self.client.put(f"/api/v1{url}", body, format="json")

    def delete(self, url: str) -> Any:
        return self.client.delete(f"/api/v1{url}")


@pytest.fixture
def api(owner_client: Any) -> Api:
    return Api(owner_client)


def inr(amount: str) -> dict[str, str]:
    return {"amount": amount, "currency": "INR"}


@pytest.fixture
def make_asset(api: Api, spend: Any) -> Any:
    """Register an appliance bought on 2026-11-10 for `amount`; returns the asset JSON."""

    def go(amount: str = "60000.00", **kw: Any) -> dict[str, Any]:
        _, line = spend(amount)
        body = {
            "category": "appliance",
            "name": "Washing machine",
            "capitalise_mode": "from_purchase",
            "lines": [{"line_id": str(line.id), "amount": inr(amount)}],
        }
        body.update(kw)
        response = api.post("/assets", body)
        assert response.status_code == 201, response.content
        out: dict[str, Any] = response.json()
        return out

    return go
