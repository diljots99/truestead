"""Vehicle and property details, and expiry dates with renewals (US6)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from django.db import transaction

from pfm.assets.application import audit as audit_log
from pfm.assets.application import core
from pfm.assets.application.register import SERIAL_PURPOSE
from pfm.assets.infrastructure.models import Asset, AssetExpiry, PropertyDetails, VehicleDetails
from pfm.audit.application.services import AuditActor
from pfm.common import fieldcrypt
from pfm.common.problems import NotVisible, Problem
from pfm.identity.application import people
from pfm.identity.application.membership import Actor

FUELS = ("petrol", "diesel", "cng", "electric", "hybrid", "other")
PROPERTY_TYPES = ("flat", "house", "plot", "commercial", "agricultural", "other")
EXPIRY_KINDS = ("insurance", "pollution", "registration", "fitness", "other")
REG_PURPOSE = "asset-registration"
ADDRESS_PURPOSE = "asset-address"
REGISTRY_PURPOSE = "asset-registry-ref"
TAX_PURPOSE = "asset-tax-ref"


@transaction.atomic
def put_vehicle(
    actor: Actor, audit: AuditActor, asset: Asset, data: dict[str, Any]
) -> VehicleDetails:
    core.require_owner(actor)
    if asset.category != "vehicle":
        raise Problem("Vehicle details belong to a vehicle.", code="wrong_category")
    row, _ = VehicleDetails.objects.get_or_create(
        asset=asset, defaults={"created_by": audit.actor_id}
    )
    if data.get("fuel_type") is not None:
        if data["fuel_type"] not in FUELS:
            raise Problem("Choose a fuel type from the list.")
        row.fuel_type = data["fuel_type"]
    for name in (
        "variant",
        "manufacture_year",
        "odometer_km",
        "odometer_date",
        "insurance_policy_id",
    ):
        if name in data:
            setattr(row, name, data[name])
    registration = data.get("registration_number")
    if registration:
        value = str(registration).strip()
        row.registration_enc = fieldcrypt.seal(REG_PURPOSE, value)
        row.registration_last4 = value[-4:]
        row.registration_blind_index = fieldcrypt.blind_index(REG_PURPOSE, value)
        code = data.get("registration_state_code") or value[:2].upper()
        row.registration_state_code = code if len(code) == 2 and code.isalpha() else None
    elif "registration_state_code" in data:
        row.registration_state_code = data["registration_state_code"]
    row.save()
    audit_log.record(
        audit,
        "record",
        "asset_vehicle",
        row.id,
        after={"fuel_type": row.fuel_type, "registration_last4": row.registration_last4},
    )
    return row  # type: ignore[no-any-return]


def vehicle_json(row: VehicleDetails) -> dict[str, Any]:
    return {
        "registration_masked": f"******{row.registration_last4}"
        if row.registration_last4
        else None,
        "registration_state_code": row.registration_state_code,
        "fuel_type": row.fuel_type,
        "variant": row.variant,
        "manufacture_year": row.manufacture_year,
        "odometer_km": row.odometer_km,
        "odometer_date": row.odometer_date.isoformat() if row.odometer_date else None,
        "insurance_policy_id": str(row.insurance_policy_id) if row.insurance_policy_id else None,
    }


@transaction.atomic
def put_property(
    actor: Actor, audit: AuditActor, asset: Asset, data: dict[str, Any]
) -> PropertyDetails:
    core.require_owner(actor)
    if asset.category != "property":
        raise Problem("Property details belong to a property.", code="wrong_category")
    row, _ = PropertyDetails.objects.get_or_create(
        asset=asset, defaults={"created_by": audit.actor_id}
    )
    if data.get("property_type") is not None:
        if data["property_type"] not in PROPERTY_TYPES:
            raise Problem("Choose a property type from the list.")
        row.property_type = data["property_type"]
    for name in ("city", "locality", "pin_code", "insurance_policy_id"):
        if name in data:
            setattr(row, name, data[name])
    if "area_sqft" in data:  # pragma: no branch
        row.area_sqft = None if data["area_sqft"] in (None, "") else Decimal(str(data["area_sqft"]))
    if data.get("address"):
        row.address_sealed = fieldcrypt.seal(ADDRESS_PURPOSE, str(data["address"]))
    if "registry_ref" in data:
        text = str(data["registry_ref"] or "").strip()
        row.registry_ref_sealed = fieldcrypt.seal(REGISTRY_PURPOSE, text) if text else None
    if "property_tax_ref" in data:
        text = str(data["property_tax_ref"] or "").strip()
        row.tax_ref_sealed = fieldcrypt.seal(TAX_PURPOSE, text) if text else None
        row.tax_ref_last4 = text[-4:] if text else None
    if "possession_person_ids" in data:
        row.possession_person_ids = _possession(data["possession_person_ids"])
    row.save()
    audit_log.record(
        audit,
        "record",
        "asset_property",
        row.id,
        after={
            "property_type": row.property_type,
            "city": row.city,
            "fields": sorted(data),  # names only: no address or reference is ever audited
        },
    )
    return row  # type: ignore[no-any-return]


def _possession(raw: Any) -> list[str]:
    if not isinstance(raw, list):
        raise Problem("Send the people in possession as a list.")
    out: list[str] = []
    for item in raw:
        try:
            person = people.get_person(uuid.UUID(str(item)))
        except ValueError as exc:
            raise Problem("That isn't a valid id.") from exc
        except NotVisible as exc:
            raise Problem("Choose people from your household record.") from exc
        if str(person.id) not in out:
            out.append(str(person.id))
    return out


def reveal_property(actor: Actor, audit: AuditActor, asset: Asset) -> dict[str, Any]:
    """The owner reads back what was sealed; each reveal is audited (field names only)."""
    core.require_owner(actor)
    if asset.category != "property":
        raise Problem("Property details belong to a property.", code="wrong_category")
    row = PropertyDetails.objects.filter(asset=asset).first()

    def opened(purpose: str, blob: Any) -> str | None:
        return fieldcrypt.unseal(purpose, bytes(blob)) if blob else None

    out = {
        "address": opened(ADDRESS_PURPOSE, row.address_sealed) if row else None,
        "registry_ref": opened(REGISTRY_PURPOSE, row.registry_ref_sealed) if row else None,
        "property_tax_ref": opened(TAX_PURPOSE, row.tax_ref_sealed) if row else None,
    }
    audit_log.record(audit, "reveal", "asset_property", asset.id, after={"fields": sorted(out)})
    return out


def property_json(row: PropertyDetails) -> dict[str, Any]:
    return {
        "property_type": row.property_type,
        "city": row.city,
        "locality": row.locality,
        "pin_code": row.pin_code,
        "area_sqft": None if row.area_sqft is None else f"{row.area_sqft}",
        "address_set": bool(row.address_sealed),
        "registry_ref_set": bool(row.registry_ref_sealed),
        "property_tax_ref_last4": row.tax_ref_last4,
        "possession_person_ids": list(row.possession_person_ids),
        "insurance_policy_id": str(row.insurance_policy_id) if row.insurance_policy_id else None,
    }


@transaction.atomic
def add_expiry(
    actor: Actor,
    audit: AuditActor,
    asset: Asset,
    kind: str,
    due_date: dt.date,
    reminder_lead_days: int | None = None,
    supersedes_id: uuid.UUID | None = None,
    document_id: uuid.UUID | None = None,
) -> AssetExpiry:
    core.require_owner(actor)
    if kind not in EXPIRY_KINDS:
        raise Problem("Choose an expiry kind from the list.")
    if asset.category not in ("vehicle", "property") and kind != "other":
        raise Problem("Insurance, pollution, registration and fitness dates belong to vehicles.")
    if supersedes_id is not None:
        old = AssetExpiry.objects.filter(id=supersedes_id, asset=asset).first()
        if old is None:
            raise NotVisible("No such expiry on this asset.")
        if AssetExpiry.objects.filter(supersedes_id=old.id).exists():
            raise Problem("That date was already renewed.")
    row = AssetExpiry.objects.create(
        asset=asset,
        kind=kind,
        due_date=due_date,
        reminder_lead_days=reminder_lead_days,
        supersedes_id=supersedes_id,
        document_id=document_id,
        created_by=audit.actor_id,
    )
    audit_log.record(
        audit,
        "record",
        "asset_expiry",
        row.id,
        after={
            "kind": kind,
            "due_date": str(due_date),
            "renews": str(supersedes_id) if supersedes_id else None,
        },
    )
    return row  # type: ignore[no-any-return]


def current_expiries(asset: Asset) -> list[AssetExpiry]:
    rows = list(AssetExpiry.objects.filter(asset=asset).order_by("due_date"))
    superseded = {r.supersedes_id for r in rows if r.supersedes_id}
    return [r for r in rows if r.id not in superseded]


def expiry_json(row: AssetExpiry, today: dt.date) -> dict[str, Any]:
    days = (row.due_date - today).days
    return {
        "id": str(row.id),
        "kind": row.kind,
        "due_date": row.due_date.isoformat(),
        "reminder_lead_days": row.reminder_lead_days,
        "days_left": days,
        "state": "expired"
        if days < 0
        else "due_soon"
        if days <= (row.reminder_lead_days or 15)
        else "ok",
        "document_id": str(row.document_id) if row.document_id else None,
    }


_ = SERIAL_PURPOSE
