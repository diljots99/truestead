"""Fixtures for investments tests: a household, people, shared reference rows and holdings."""

from __future__ import annotations

import contextlib
import datetime as dt
from collections.abc import Callable, Iterator
from decimal import Decimal
from typing import Any

import pytest
from django.conf import settings
from django.db import connection

from pfm.audit.application.services import AuditActor
from pfm.identity.application.membership import actor_for
from pfm.identity.infrastructure.models import Person
from pfm.investments.application import holdings
from pfm.investments.application import transactions as txns
from pfm.investments.infrastructure.models import Holding, Instrument, PublishedPrice

D = dt.date
dec = Decimal


@contextlib.contextmanager
def owner_role() -> Iterator[None]:
    """Shared reference data is written as the owner role, as the loader commands do."""
    with connection.cursor() as cursor:
        cursor.execute("RESET ROLE")
    try:
        yield
    finally:
        with connection.cursor() as cursor:
            cursor.execute(f"SET ROLE {settings.APP_DB_ROLE}")


@pytest.fixture
def people(household: Any) -> dict[str, Any]:
    owner = actor_for(household["owner"].pk).person_id
    spouse = Person.objects.create(display_name="Asha", kind="other", relationship="spouse").id
    return {"owner": owner, "spouse": spouse}


@pytest.fixture
def actor(household: Any) -> Any:
    return actor_for(household["owner"].pk)


@pytest.fixture
def audit(household: Any) -> AuditActor:
    return AuditActor("user", str(household["owner"].pk), "api", "test")


@pytest.fixture
def make_instrument() -> Callable[..., Instrument]:
    counter = iter(range(1, 10_000))

    def make(**overrides: Any) -> Instrument:
        n = next(counter)
        fields: dict[str, Any] = {
            "kind": "mf_scheme",
            "identifier_type": "amfi_code",
            "identifier": f"1{n:05d}",
            "name": f"Sample Fund {n}",
            "official_category": "Equity Scheme - Large Cap Fund",
            "quantity_decimals": 3,
        }
        fields.update(overrides)
        with owner_role():
            return Instrument.objects.create(**fields)

    return make


@pytest.fixture
def make_price() -> Callable[..., PublishedPrice]:
    def make(instrument: Instrument, day: dt.date, value: str, source: str = "amfi") -> Any:
        with owner_role():
            return PublishedPrice.objects.create(
                instrument=instrument,
                price_date=day,
                price=dec(value),
                currency=instrument.currency,
                source=source,
                fetched_at=dt.datetime(2026, 11, 30, tzinfo=dt.UTC),
            )

    return make


@pytest.fixture
def fund(make_instrument: Callable[..., Instrument]) -> Instrument:
    return make_instrument()


@pytest.fixture
def make_holding(
    actor: Any, audit: AuditActor, people: dict[str, Any], fund: Instrument
) -> Callable[..., Holding]:
    def make(**overrides: Any) -> Holding:
        spec = holdings.HoldingSpec(
            kind=overrides.pop("kind", "mutual_fund"),
            display_name=overrides.pop("display_name", "Sample Fund folio"),
            shares=overrides.pop("shares", [(people["owner"], dec(100), None)]),
            effective_from=overrides.pop("effective_from", D(2020, 1, 1)),
            instrument_id=overrides.pop("instrument_id", fund.id),
            **overrides,
        )
        return holdings.create_holding(actor, audit, spec)

    return make


@pytest.fixture
def buy(actor: Any, audit: AuditActor) -> Callable[..., Any]:
    def do(holding: Holding, day: dt.date, units: str, price: str, **extra: Any) -> Any:
        return txns.record(
            actor,
            audit,
            holding,
            txns.TxnInput(
                extra.pop("type", "purchase"),
                day,
                quantity=dec(units),
                price=dec(price),
                **extra,
            ),
        )

    return do


@pytest.fixture
def sell(actor: Any, audit: AuditActor) -> Callable[..., Any]:
    def do(holding: Holding, day: dt.date, units: str, price: str, **extra: Any) -> Any:
        return txns.record(
            actor,
            audit,
            holding,
            txns.TxnInput(
                extra.pop("type", "redemption"),
                day,
                quantity=dec(units),
                price=dec(price),
                **extra,
            ),
        )

    return do
