"""US1: managed property, share sets, units, occupancy (T032 to T039)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal as D
from typing import Any

import pytest

from pfm.audit.application.services import AuditActor
from pfm.properties.application import properties as svc
from pfm.properties.application import tenancies
from pfm.properties.application.errors import AlreadyManaged, Conflict, Invalid, NotFound
from pfm.properties.domain.shares import Share
from pfm.properties.infrastructure import models as m
from tests.integration.properties.conftest import TODAY, tenancy_input

pytestmark = pytest.mark.django_db
A, B = uuid.UUID(int=11), uuid.UUID(int=12)


def test_enable_twice_refused_and_no_duplicate(actor: AuditActor, prop: m.ManagedProperty) -> None:
    with pytest.raises(AlreadyManaged):
        svc.enable_management(actor, prop.asset_id, "let_out", A)
    assert m.ManagedProperty.objects.filter(asset_id=prop.asset_id).count() == 1
    assert prop.name == "Flat 4B"
    assert svc.get_property(prop.id) == prop


def test_enable_validations(actor: AuditActor, fakes: Any) -> None:
    with pytest.raises(Invalid):
        svc.enable_management(actor, uuid.uuid4(), "castle", A)
    with pytest.raises(NotFound):
        svc.enable_management(actor, uuid.uuid4(), "let_out", A)
    with pytest.raises(NotFound):
        svc.get_property(uuid.uuid4())
    with pytest.raises(NotFound):
        svc.get_unit(uuid.uuid4())


def test_update_property(actor: AuditActor, prop: m.ManagedProperty) -> None:
    svc.update_property(
        actor,
        prop,
        {
            "use": "partly_let",
            "person_in_charge_id": B,
            "contact_for_tenants": {"name": "Ravi"},
            "settings": {"rent_overdue_grace_days": 7},
        },
    )
    prop.refresh_from_db()
    assert prop.use == "partly_let" and prop.settings["rent_overdue_grace_days"] == 7
    assert prop.settings["agreement_end_reminder_days"] == 45
    with pytest.raises(Invalid):
        svc.update_property(actor, prop, {"use": "castle"})


def test_shares_default_to_legal_then_effective_dated(
    actor: AuditActor, prop: m.ManagedProperty
) -> None:
    shares, basis = svc.shares_in_force(prop, "income", TODAY)
    assert basis == "legal" and [s.percent for s in shares] == [D("50"), D("50")]
    svc.set_shares(
        actor, prop, "income", dt.date(2026, 4, 1), [Share(A, D("70")), Share(B, D("30"))], "agreed"
    )
    svc.set_shares(actor, prop, "income", dt.date(2027, 4, 1), [Share(A, D("100"))], "buyout")
    shares, basis = svc.shares_in_force(prop, "income", TODAY)
    assert basis == "responsibility" and shares[0].percent == D("70")
    shares, _ = svc.shares_in_force(prop, "income", dt.date(2027, 6, 1))
    assert len(shares) == 1
    _, basis = svc.shares_in_force(prop, "income", dt.date(2025, 1, 1))
    assert basis == "legal"
    # expense stays on legal: two independent sets
    assert svc.shares_in_force(prop, "expense", TODAY)[1] == "legal"


def test_share_set_validation(actor: AuditActor, prop: m.ManagedProperty) -> None:
    with pytest.raises(Invalid):
        svc.set_shares(actor, prop, "income", TODAY, [Share(A, D("60")), Share(B, D("30"))], "")
    with pytest.raises(Invalid):
        svc.set_shares(actor, prop, "profit", TODAY, [Share(A, D("100"))], "")
    svc.set_shares(actor, prop, "income", TODAY, [Share(A, D("100"))], "")
    with pytest.raises(Conflict):
        svc.set_shares(actor, prop, "income", TODAY, [Share(B, D("100"))], "")


def test_shares_when_asset_vanished(actor: AuditActor, prop: m.ManagedProperty, fakes: Any) -> None:
    fakes.assets.clear()
    assert svc.shares_in_force(prop, "income", TODAY) == ([], "legal")


def test_units(actor: AuditActor, prop: m.ManagedProperty) -> None:
    u = svc.add_unit(actor, prop, "Shop 1", "shop")
    with pytest.raises(Conflict):
        svc.add_unit(actor, prop, "Shop 1", "shop")
    with pytest.raises(Invalid):
        svc.add_unit(actor, prop, " ", "shop")
    with pytest.raises(Invalid):
        svc.add_unit(actor, prop, "X", "castle")
    other = svc.add_unit(actor, prop, "Shop 2", "shop")
    svc.update_unit(
        actor,
        u,
        {"name": "Shop One", "asking_rent": D("9000"), "area_sqft": D("120"), "status": "retired"},
    )
    u.refresh_from_db()
    assert u.name == "Shop One" and u.status == "retired" and u.asking_rent == D("9000")
    svc.update_unit(actor, u, {"name": "Shop One"})
    with pytest.raises(Conflict):
        svc.update_unit(actor, other, {"name": "Shop One"})
    with pytest.raises(Invalid):
        svc.update_unit(actor, other, {"status": "gone"})


def test_occupancy_is_computed_from_tenancies(
    actor: AuditActor, prop: m.ManagedProperty, unit: m.Unit
) -> None:
    assert svc.occupancy(prop, TODAY) == {unit.id: "vacant"}
    t = tenancies.create_tenancy(actor, tenancy_input(unit, start_date=dt.date(2026, 11, 1)), TODAY)
    assert svc.occupancy(prop, TODAY) == {unit.id: "occupied"}
    tenancies.give_notice(actor, t, TODAY)
    assert svc.occupancy(prop, TODAY) == {unit.id: "notice"}
    t.status = "closed"
    t.save()
    assert svc.occupancy(prop, TODAY) == {unit.id: "vacant"}
