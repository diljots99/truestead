"""Fixtures for accounts tests: people, and a helper that registers accounts through the API."""

from __future__ import annotations

from itertools import count
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.identity.application.membership import actor_for
from pfm.identity.infrastructure.models import Person

_keys = count(1)


def inr(amount: str) -> dict[str, str]:
    return {"amount": amount, "currency": "INR"}


def post(client: APIClient, url: str, body: dict[str, Any] | None = None, **headers: Any) -> Any:
    return client.post(
        f"/api/v1{url}",
        body or {},
        format="json",
        HTTP_IDEMPOTENCY_KEY=f"acc-key-{next(_keys):012d}",
        **headers,
    )


@pytest.fixture
def folks(household: Any) -> dict[str, Any]:
    """The owner's person, a spouse, a mother, and someone outside the household."""
    owner = actor_for(household["owner"].pk).person_id
    return {
        "owner": owner,
        "spouse": Person.objects.create(
            display_name="Asha", kind="other", relationship="spouse"
        ).id,
        "mother": Person.objects.create(
            display_name="Mother", kind="other", relationship="parent"
        ).id,
        "friend": Person.objects.create(
            display_name="Ravi", kind="other", relationship="friend", in_household=False
        ).id,
    }


def sole(person: Any) -> list[dict[str, Any]]:
    return [{"person_id": str(person), "legal_pct": "100"}]


def payload(folks: dict[str, Any], **overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "type": "savings",
        "institution_code": "HDFC",
        "nickname": "HDFC Savings",
        "currency": "INR",
        "last4": "1234",
        "open_date": "2026-04-01",
        "opening_balance": inr("25000.00"),
        "holders": sole(folks["owner"]),
    }
    body.update(overrides)
    return body


@pytest.fixture
def register(owner_client: APIClient, folks: dict[str, Any]) -> Any:
    def go(**overrides: Any) -> Any:
        return post(owner_client, "/financial-accounts", payload(folks, **overrides))

    return go


@pytest.fixture
def pair(register: Any) -> dict[str, Any]:
    """Two tracked savings accounts: HDFC Savings (₹50,000) and SBI Savings (₹1,000)."""
    hdfc = register(nickname="HDFC Savings", opening_balance=inr("50000.00")).json()
    sbi = register(
        nickname="SBI Savings", institution_code="SBI", last4="5678", opening_balance=inr("1000.00")
    ).json()
    return {
        "hdfc": hdfc,
        "sbi": sbi,
        "out": hdfc["ledger_account_id"],
        "in": sbi["ledger_account_id"],
    }
