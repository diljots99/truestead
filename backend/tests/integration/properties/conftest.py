from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest

from pfm.audit.application.services import AuditActor
from pfm.properties.application import ports, properties, tenancies
from pfm.properties.infrastructure import models as m
from tests.fakes.properties_ports import Fakes, bound

TODAY = dt.date(2026, 11, 30)


@pytest.fixture
def fakes(household: Any) -> Iterator[Fakes]:
    with bound() as f:
        yield f


@pytest.fixture
def actor(household: Any) -> AuditActor:
    return AuditActor("user", str(household["owner"].pk), "api", "")


@pytest.fixture
def asset_id(fakes: Fakes) -> uuid.UUID:
    asset = uuid.uuid4()
    holders = (
        ports.LegalHolder(uuid.UUID(int=11), Decimal("50")),
        ports.LegalHolder(uuid.UUID(int=12), Decimal("50")),
    )
    fakes.assets[asset] = ports.AssetInfo(asset, "Flat 4B", holders)
    return asset


@pytest.fixture
def prop(actor: AuditActor, asset_id: uuid.UUID) -> m.ManagedProperty:
    return properties.enable_management(actor, asset_id, "let_out", uuid.UUID(int=11))


@pytest.fixture
def unit(actor: AuditActor, prop: m.ManagedProperty) -> m.Unit:
    return properties.add_unit(actor, prop, "Flat A", "flat", asking_rent=Decimal("30000"))


def tenancy_input(unit: m.Unit, **kw: Any) -> tenancies.TenancyInput:
    base: dict[str, Any] = {
        "unit_id": unit.id,
        "party": tenancies.PartyInput(
            uuid.uuid4(), "Asha Rao", phone="9800012345", pan="ABCDE1234F", vpas=("asha@upi",)
        ),
        "start_date": dt.date(2026, 12, 1),
        "end_date": None,
        "collection_account_id": uuid.UUID(int=77),
        "collecting_person_id": uuid.UUID(int=11),
        "term": tenancies.TermInput(
            dt.date(2026, 12, 1), Decimal("25000"), 5, "percent", Decimal("5"), 12
        ),
        "deposit_amount": Decimal("75000"),
    }
    base.update(kw)
    return tenancies.TenancyInput(**base)


@pytest.fixture
def tenancy(actor: AuditActor, unit: m.Unit) -> m.Tenancy:
    return tenancies.create_tenancy(actor, tenancy_input(unit), TODAY)
