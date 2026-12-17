"""Fixtures for loan tests: a household with a bank account, and loan-making helpers."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.audit.application.services import AuditActor
from pfm.identity.application.membership import Actor, actor_for
from pfm.loans.application import register as register_service
from pfm.loans.application.register import NewLoan, TermInput
from tests.integration.accounts import conftest as accounts_conftest
from tests.integration.accounts.conftest import inr, payload, post

folks = accounts_conftest.folks  # the same fixture, available to this folder's tests
D = Decimal
DAY = dt.date


@pytest.fixture
def actor(household: Any) -> Actor:
    return actor_for(household["owner"].pk)


@pytest.fixture
def audit(household: Any) -> AuditActor:
    return AuditActor("user", str(household["owner"].pk), "api", "")


@pytest.fixture
def bank(owner_client: APIClient, folks: dict[str, Any]) -> dict[str, Any]:
    response = post(
        owner_client,
        "/financial-accounts",
        payload(folks, nickname="HDFC Savings", opening_balance=inr("500000.00")),
    )
    assert response.status_code == 201, response.json()
    return response.json()  # type: ignore[no-any-return]


def holders(folks: dict[str, Any], who: str = "owner", legal: str = "100") -> list[Any]:
    return [(folks[who], D(legal), None)]


@pytest.fixture
def make_loan(actor: Actor, audit: AuditActor, folks: dict[str, Any], bank: dict[str, Any]) -> Any:
    def go(**overrides: Any) -> Any:
        data: dict[str, Any] = {
            "kind": "personal",
            "nickname": "Sample personal loan",
            "currency": "INR",
            "open_date": DAY(2026, 4, 1),
            "holders": holders(folks),
            "lender_institution_code": "HDFC",
            "last4": "9876",
            "sanctioned_amount": D("2400000.00"),
            "start_date": DAY(2026, 4, 1),
            "emi_day": 5,
            "repaying_financial_account_id": bank["id"],
            "terms": TermInput(
                DAY(2026, 4, 1), fixed_rate=D("12"), emi_amount=D("32500.00"), tenure_months=96
            ),
            "opening_outstanding": D("2295000.00"),
            "opening_date": DAY(2026, 4, 1),
        }
        data.update(overrides)
        return register_service.register_loan(actor, audit, NewLoan(**data))

    return go
