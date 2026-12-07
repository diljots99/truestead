"""Edge paths: unavailable ports, crypto failures, races and API input errors."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal as D
from typing import Any
from unittest import mock

import pytest
from django.db import IntegrityError
from rest_framework.test import APIClient

from pfm.audit.application.services import AuditActor
from pfm.properties.application import deposits, ports, properties, tenancies
from pfm.properties.application.errors import AlreadyManaged, Conflict, Invalid, PortUnavailable
from pfm.properties.infrastructure import crypto
from pfm.properties.infrastructure import models as m
from pfm.properties.infrastructure.models import ManagedProperty, TenantParty
from tests.integration.properties.conftest import TODAY, tenancy_input

pytestmark = pytest.mark.django_db
BASE = "/api/v1"


def test_unbound_ports_refuse_loudly() -> None:
    names = ("asset", "ledger", "obligations", "reporting")
    saved = {n: ports._bound.get(n) for n in names}
    for n in names:
        ports.bind(n, None)
    try:
        with pytest.raises(PortUnavailable):
            ports.ledger().get_credit(uuid.uuid4())
        with pytest.raises(PortUnavailable):
            ports.asset().get_property_asset(uuid.uuid4())
        with pytest.raises(PortUnavailable):
            ports.obligations().create_refund_obligation(uuid.uuid4(), D(1), TODAY, "INR")
        ports.bind("ledger", object())
        assert ports.ledger() is not None
    finally:
        for n, old in saved.items():
            ports.bind(n, old)


def test_crypto_edges(household: Any) -> None:
    tid = uuid.uuid4()
    blob = crypto.encrypt(tid, "secret")
    with pytest.raises(crypto.CryptoError):
        crypto.decrypt(tid, b"short")
    with pytest.raises(crypto.CryptoError):
        crypto.decrypt(uuid.uuid4(), blob)
    assert crypto.mask(None) is None and crypto.mask("1234") == "••••1234"


def test_enable_race(actor: AuditActor, asset_id: uuid.UUID) -> None:
    with (
        mock.patch.object(ManagedProperty.objects.__class__, "create", side_effect=IntegrityError),
        pytest.raises(AlreadyManaged),
    ):
        properties.enable_management(actor, asset_id, "let_out", uuid.uuid4())


def test_tenancy_race_email_and_gap(actor: AuditActor, unit: m.Unit) -> None:
    data = tenancy_input(
        unit,
        party=tenancies.PartyInput(uuid.uuid4(), "B", email="b@example.test"),
        end_date=dt.date(2026, 12, 31),
    )
    first = tenancies.create_tenancy(actor, data, TODAY)
    assert first.primary_tenant.email_ciphertext
    later = tenancy_input(unit, start_date=dt.date(2027, 2, 1))
    tenancies.create_tenancy(actor, later, TODAY)  # no overlap: a gap between the two
    with (
        mock.patch.object(TenantParty.objects.__class__, "create", side_effect=IntegrityError),
        mock.patch("pfm.properties.application.tenancies.m.Tenancy.objects") as tm,
    ):
        tm.filter.return_value = []
        tm.create.side_effect = IntegrityError
        with pytest.raises(Conflict):
            tenancies.create_tenancy(
                actor, tenancy_input(unit, start_date=dt.date(2030, 1, 1)), TODAY
            )


def test_negative_held_cannot_settle(actor: AuditActor, tenancy: m.Tenancy) -> None:
    m.DepositEvent.objects.create(tenancy=tenancy, kind="refund", amount=D("10"), occurred_on=TODAY)
    deposits.start_move_out(actor, tenancy, TODAY, "", [])
    with pytest.raises(Invalid):
        deposits.settle(actor, tenancy, TODAY)


def test_update_property_partial(actor: AuditActor, prop: m.ManagedProperty) -> None:
    properties.update_property(actor, prop, {})
    assert prop.use == "let_out"


def test_api_input_errors(
    owner_client: APIClient, fakes: Any, prop: m.ManagedProperty, unit: m.Unit
) -> None:
    pid = prop.id
    assert (
        owner_client.post(
            f"{BASE}/properties/{pid}/units",
            {"name": "Z", "type": "flat", "asking_rent": "abc"},
            format="json",
        ).status_code
        == 422
    )
    assert (
        owner_client.put(
            f"{BASE}/properties/{pid}/shares",
            {"kind": "income", "effective_from": "bad", "shares": []},
            format="json",
        ).status_code
        == 422
    )
    assert owner_client.post(f"{BASE}/properties", [1], format="json").status_code == 422
    assert (
        owner_client.post(
            f"{BASE}/properties/{pid}/units", {"name": "Flat A", "type": "flat"}, format="json"
        ).status_code
        == 409
    )
    ports.bind("ledger", None)


def test_unavailable_ledger_is_503(owner_client: APIClient, tenancy: m.Tenancy, fakes: Any) -> None:
    ports.bind("ledger", None)
    url = f"{BASE}/tenancies/{tenancy.id}/rent-matches"
    assert owner_client.post(url, {"entry_id": str(uuid.uuid4())}, format="json").status_code == 503


def test_field_key_setting(settings: Any, household: Any) -> None:
    settings.PROPERTY_FIELD_KEY = "k" * 32
    tid = uuid.uuid4()
    assert crypto.decrypt(tid, crypto.encrypt(tid, "x")) == "x"


def test_invalid_use_is_422(owner_client: APIClient, fakes: Any, asset_id: uuid.UUID) -> None:
    body = {"asset_id": str(asset_id), "use": "castle", "person_in_charge_id": str(uuid.uuid4())}
    assert owner_client.post(f"{BASE}/properties", body, format="json").status_code == 422
