# mypy: disable-error-code="no-any-return"
"""Managed properties, responsibility shares and units (US1: T037 to T039)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from django.db import IntegrityError, transaction

from pfm.properties.application import ports
from pfm.properties.application.audit import AuditActor, audit
from pfm.properties.application.errors import AlreadyManaged, Conflict, Invalid, NotFound
from pfm.properties.domain import shares as share_rules
from pfm.properties.infrastructure import models as m

DEFAULT_SETTINGS = {"rent_overdue_grace_days": 5, "agreement_end_reminder_days": 45}
USES = {"self_occupied", "let_out", "partly_let", "vacant"}
UNIT_TYPES = {"house", "flat", "shop", "office", "plot", "building", "room", "parking"}


def get_property(property_id: uuid.UUID) -> m.ManagedProperty:
    try:
        return m.ManagedProperty.objects.get(id=property_id)
    except m.ManagedProperty.DoesNotExist as exc:
        raise NotFound("That property is not managed here.") from exc


def get_unit(unit_id: uuid.UUID) -> m.Unit:
    try:
        return m.Unit.objects.get(id=unit_id)
    except m.Unit.DoesNotExist as exc:
        raise NotFound("That unit does not exist.") from exc


@transaction.atomic
def enable_management(
    actor: AuditActor,
    asset_id: uuid.UUID,
    use: str,
    person_in_charge_id: uuid.UUID,
    contact_for_tenants: dict[str, Any] | None = None,
) -> m.ManagedProperty:
    if use not in USES:
        raise Invalid("Choose how the property is used.")
    info = ports.asset().get_property_asset(asset_id)
    if info is None:
        raise NotFound("That property is not in the asset register.")
    if m.ManagedProperty.objects.filter(asset_id=asset_id).exists():
        raise AlreadyManaged("This property is already managed; open it instead.")
    try:
        with transaction.atomic():
            prop = m.ManagedProperty.objects.create(
                asset_id=asset_id,
                name=info.name,
                use=use,
                person_in_charge_id=person_in_charge_id,
                contact_for_tenants=contact_for_tenants,
                settings=dict(DEFAULT_SETTINGS),
                created_by=str(actor.actor_id),
            )
    except IntegrityError as exc:  # a concurrent enable
        raise AlreadyManaged("This property is already managed; open it instead.") from exc
    audit(actor, "property.enable", "managed_property", prop.id, None, {"asset_id": str(asset_id)})
    return prop


@transaction.atomic
def update_property(
    actor: AuditActor, prop: m.ManagedProperty, changes: dict[str, Any]
) -> m.ManagedProperty:
    before = {"use": prop.use, "person_in_charge_id": str(prop.person_in_charge_id)}
    if "use" in changes:
        if changes["use"] not in USES:
            raise Invalid("Choose how the property is used.")
        prop.use = changes["use"]
    if "person_in_charge_id" in changes:
        prop.person_in_charge_id = changes["person_in_charge_id"]
    if "contact_for_tenants" in changes:
        prop.contact_for_tenants = changes["contact_for_tenants"]
    if "settings" in changes:
        prop.settings = {**prop.settings, **changes["settings"]}
    prop.save()
    audit(
        actor,
        "property.update",
        "managed_property",
        prop.id,
        before,
        {k: str(v) for k, v in changes.items()},
    )
    return prop


def _legal_shares(prop: m.ManagedProperty) -> list[share_rules.Share]:
    info = ports.asset().get_property_asset(prop.asset_id)
    if info is None:
        return []
    return [share_rules.Share(h.person_id, h.percent) for h in info.legal_holders]


def shares_in_force(
    prop: m.ManagedProperty, kind: str, on: dt.date
) -> tuple[list[share_rules.Share], str]:
    """The share set in force at a date, falling back to the legal holders (R5)."""
    rows = list(m.PropertyShareSet.objects.filter(property=prop, kind=kind))
    sets = [
        share_rules.ShareSet(
            r.effective_from,
            tuple(
                share_rules.Share(uuid.UUID(s["person_id"]), Decimal(str(s["percent"])))
                for s in r.shares
            ),
        )
        for r in rows
    ]
    current = share_rules.in_force(sets, on)
    if current is None:
        return _legal_shares(prop), "legal"
    return list(current.shares), "responsibility"


@transaction.atomic
def set_shares(
    actor: AuditActor,
    prop: m.ManagedProperty,
    kind: str,
    effective_from: dt.date,
    shares: list[share_rules.Share],
    reason: str,
) -> m.PropertyShareSet:
    if kind not in ("income", "expense"):
        raise Invalid("Shares are for income or expense.")
    try:
        valid = share_rules.validate_shares(shares)
    except share_rules.ShareError as exc:
        raise Invalid(str(exc)) from exc
    if m.PropertyShareSet.objects.filter(
        property=prop, kind=kind, effective_from=effective_from
    ).exists():
        raise Conflict("A share set already starts on that date; choose a later date.")
    row = m.PropertyShareSet.objects.create(
        property=prop,
        kind=kind,
        effective_from=effective_from,
        shares=[{"person_id": str(s.person_id), "percent": str(s.percent)} for s in valid],
        reason=reason,
        created_by=str(actor.actor_id),
    )
    audit(actor, "shares.set", "property_share_set", row.id, None, {"kind": kind})
    return row


@transaction.atomic
def add_unit(
    actor: AuditActor,
    prop: m.ManagedProperty,
    name: str,
    unit_type: str,
    area_sqft: Decimal | None = None,
    asking_rent: Decimal | None = None,
) -> m.Unit:
    if not name.strip():
        raise Invalid("Give the unit a name.")
    if unit_type not in UNIT_TYPES:
        raise Invalid("Choose a unit type from the list.")
    if m.Unit.objects.filter(property=prop, name=name).exists():
        raise Conflict("This property already has a unit with that name.")
    unit = m.Unit.objects.create(
        property=prop,
        name=name,
        type=unit_type,
        area_sqft=area_sqft,
        asking_rent=asking_rent,
        created_by=str(actor.actor_id),
    )
    audit(actor, "unit.add", "unit", unit.id, None, {"name": name})
    return unit


@transaction.atomic
def update_unit(actor: AuditActor, unit: m.Unit, changes: dict[str, Any]) -> m.Unit:
    if "name" in changes and changes["name"] != unit.name:
        if m.Unit.objects.filter(property=unit.property, name=changes["name"]).exists():
            raise Conflict("This property already has a unit with that name.")
        unit.name = changes["name"]
    if "asking_rent" in changes:
        unit.asking_rent = changes["asking_rent"]
    if "area_sqft" in changes:
        unit.area_sqft = changes["area_sqft"]
    if "status" in changes:
        if changes["status"] not in ("active", "retired"):
            raise Invalid("A unit is active or retired.")
        unit.status = changes["status"]
    unit.save()
    audit(actor, "unit.update", "unit", unit.id, None, {k: str(v) for k, v in changes.items()})
    return unit


def occupancy(prop: m.ManagedProperty, today: dt.date) -> dict[uuid.UUID, str]:
    """Computed from tenancies, never stored: occupied, notice or vacant per unit."""
    out: dict[uuid.UUID, str] = {}
    for unit in m.Unit.objects.filter(property=prop, status="active"):
        live = (
            m.Tenancy.objects.filter(unit=unit)
            .exclude(status="closed")
            .filter(start_date__lte=today)
        )
        tenancy = live.order_by("-start_date").first()
        out[unit.id] = (
            "vacant"
            if tenancy is None
            else ("notice" if tenancy.status == "notice" else "occupied")
        )
    return out
