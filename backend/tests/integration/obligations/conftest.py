"""Fixtures for obligations tests: a household, a bank account, and API helpers."""

from __future__ import annotations

import datetime as dt
from itertools import count
from typing import Any

import pytest
from rest_framework.test import APIClient

from tests.integration.accounts import conftest as accounts_conftest
from tests.integration.accounts.conftest import inr, payload, post

folks = accounts_conftest.folks

_keys = count(1)
D = dt.date


def call(client: APIClient, method: str, url: str, body: dict[str, Any] | None = None) -> Any:
    kwargs: dict[str, Any] = {"format": "json"}
    if method == "get":
        return client.get(f"/api/v1{url}", body or {})
    if method in ("post", "put", "patch"):
        kwargs["HTTP_IDEMPOTENCY_KEY"] = f"ob-key-{next(_keys):012d}"
    return getattr(client, method)(f"/api/v1{url}", body or {}, **kwargs)


def money(amount: str) -> dict[str, str]:
    return inr(amount)


def terms(folks: dict[str, Any], **over: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "amount": money("1200.00"),
        "amount_is_fixed": True,
        "schedule_kind": "monthly",
        "anchor_date": "2026-12-05",
        "payment_method": "manual",
        "responsible_person_id": str(folks["owner"]),
    }
    body.update(over)
    return body


def new_obligation(
    client: APIClient, folks: dict[str, Any], payee: str = "City Power", **over: Any
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "kind": "bill",
        "payee_label": payee,
        "terms": terms(folks, **over.pop("terms", {})),
    }
    body.update(over)
    response = call(client, "post", "/obligations", body)
    assert response.status_code == 201, response.json()
    return response.json()  # type: ignore[no-any-return]


@pytest.fixture
def bank(owner_client: APIClient, folks: dict[str, Any]) -> dict[str, Any]:
    response = post(
        owner_client,
        "/financial-accounts",
        payload(folks, nickname="HDFC Savings", opening_balance=inr("500000.00")),
    )
    assert response.status_code == 201, response.json()
    return response.json()  # type: ignore[no-any-return]


def spend(
    client: APIClient, bank: dict[str, Any], date: str, amount: str, description: str = "City Power"
) -> dict[str, Any]:
    response = post(
        client,
        "/transactions",
        {
            "kind": "expense",
            "date": date,
            "description": description,
            "amount": inr(amount),
            "from_account_id": bank["ledger_account_id"],
        },
    )
    assert response.status_code == 201, response.json()
    return response.json()  # type: ignore[no-any-return]
