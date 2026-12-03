"""Fixtures for cards tests: a household with a bank account and cards, and posting helpers."""

from __future__ import annotations

import contextlib
import datetime as dt
from collections.abc import Iterator
from itertools import count
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.accounts.application import transfers
from pfm.audit.application.services import SYSTEM
from pfm.cards.application import dto
from pfm.cards.infrastructure.models import CardProfile
from tests.integration.accounts import conftest as accounts_conftest
from tests.integration.accounts.conftest import inr, payload, post

folks = accounts_conftest.folks  # the same fixture, available to this folder's tests

_keys = count(1)


@contextlib.contextmanager
def capture(*event_types: type) -> Iterator[list[Any]]:
    """Collect published events of these types and remove only our own listener afterwards (the
    modules' own handlers, registered at start-up, must stay)."""
    from pfm.common import events

    seen: list[Any] = []
    for event_type in event_types:
        events.register(event_type, seen.append)
    try:
        yield seen
    finally:
        for event_type in event_types:
            events._handlers[event_type].remove(seen.append)


D = dt.date


def call(client: APIClient, method: str, url: str, body: dict[str, Any] | None = None) -> Any:
    kwargs: dict[str, Any] = {"format": "json"}
    if method in ("post", "put", "patch"):
        kwargs["HTTP_IDEMPOTENCY_KEY"] = f"card-key-{next(_keys):012d}"
    return (
        getattr(client, method)(f"/api/v1{url}", body or {}, **kwargs)
        if method != "get"
        else client.get(f"/api/v1{url}", body or {})
    )


def tx(client: APIClient, kind: str, date: str, amount: str, **extra: Any) -> dict[str, Any]:
    body = {
        "kind": kind,
        "date": date,
        "description": extra.pop("description", "Entry"),
        "amount": inr(amount),
        **extra,
    }
    response = post(client, "/transactions", body)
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


def make_card(
    client: APIClient,
    folks: dict[str, Any],
    nickname: str = "OneCard",
    last4: str = "4321",
    limit: str | None = "100000.00",
    **extra: Any,
) -> dict[str, Any]:
    body = payload(
        folks,
        type="credit_card",
        nickname=nickname,
        institution_code="HDFC",
        last4=last4,
        opening_balance=None,
        credit_limit=inr(limit or "0"),
        **extra,
    )
    response = post(client, "/financial-accounts", body)
    assert response.status_code == 201, response.json()
    return response.json()  # type: ignore[no-any-return]


@pytest.fixture
def card(owner_client: APIClient, folks: dict[str, Any]) -> dict[str, Any]:
    return make_card(owner_client, folks)


@pytest.fixture
def profile(card: dict[str, Any]) -> CardProfile:
    return CardProfile.objects.get(account_id=card["id"])


def spend(
    client: APIClient, card: dict[str, Any], date: str, amount: str, description: str = "Shop"
) -> dict[str, Any]:
    """A charge on the card: it raises what is owed."""
    return tx(
        client,
        "expense",
        date,
        amount,
        from_account_id=card["ledger_account_id"],
        description=description,
    )


def pay(
    client: APIClient,
    bank: dict[str, Any],
    card: dict[str, Any],
    date: str,
    amount: str,
    link: bool = True,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Pay the card from the bank: both sides recorded, linked when `link` (else one-sided)."""
    out = tx(
        client,
        "transfer",
        date,
        amount,
        from_account_id=bank["ledger_account_id"],
        description="Card bill payment",
    )
    inn = tx(
        client,
        "transfer",
        date,
        amount,
        to_account_id=card["ledger_account_id"],
        description="Payment received",
    )
    if link:
        transfers.run_matching()
        proposals = client.get("/api/v1/transfer-proposals").json()["results"]
        for p in proposals:
            assert post(client, f"/transfer-proposals/{p['id']}/confirm").status_code == 201
    return out, inn


def summary(**changes: Any) -> dto.CardSummary:
    from decimal import Decimal

    base: dict[str, Any] = dict(
        statement_date=D(2026, 11, 18),
        due_date=D(2026, 12, 7),
        opening=Decimal("10000.00"),
        purchases=Decimal("15000.00"),
        emis_billed=Decimal("0"),
        interest=Decimal("0"),
        fees=Decimal("0"),
        taxes=Decimal("0"),
        payments_credits=Decimal("1540.00"),
        total_due=Decimal("23460.00"),
        minimum_due=Decimal("1180.00"),
    )
    base.update(changes)
    return dto.CardSummary(**base)


SYS = SYSTEM


def vault_document(label: str = "statement") -> Any:
    """A document in the vault (the tests keep no real statement)."""
    from pfm.documents.application import services

    stored = services.store(
        f"anonymised card statement {label}\n".encode(),
        f"{label}.txt",
        SYSTEM,
        source="manual_upload",
    )
    return stored.document.id


def link_pending(client: APIClient) -> None:
    transfers.run_matching()
    for p in client.get("/api/v1/transfer-proposals").json()["results"]:
        assert post(client, f"/transfer-proposals/{p['id']}/confirm").status_code == 201


def record(card: dict[str, Any], label: str, **changes: Any) -> Any:
    import uuid

    from pfm.cards.application import public

    return public.record_statement(
        uuid.UUID(card["id"]), summary(**changes), dto.DocumentRef(vault_document(label)), []
    )


def bill(client: APIClient, card: dict[str, Any], statement_id: Any) -> dict[str, Any]:
    response = call(client, "get", f"/cards/{card['id']}/bills/{statement_id}")
    assert response.status_code == 200, response.json()
    return response.json()  # type: ignore[no-any-return]


@pytest.fixture
def spouse(household: Any, folks: dict[str, Any]) -> tuple[APIClient, Any]:
    """A household member (the add-on holder's login) and their person id."""
    from pfm.identity.application.membership import add_member
    from tests.conftest import make_user

    user = make_user("spouse@example.test")
    membership = add_member(user, "Asha")
    client = APIClient()
    client.force_authenticate(user)
    return client, membership.person_id
