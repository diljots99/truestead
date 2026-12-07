"""Value: owner valuations, the assistant's propose-then-accept path, and current value (US5).

Estimates are never posted. Owner and accepted-assistant valuations are Inferred, never Verified.
The assistant can only submit a proposal; only a person's accept creates a valuation (FR-012a)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from django.db import transaction

from pfm.assets.application import audit as audit_log
from pfm.assets.application import core
from pfm.assets.application import settings as asset_settings
from pfm.assets.domain.valuation import CurrentValue, StatedValue, current_value
from pfm.assets.infrastructure.models import (
    Asset,
    AssetValuation,
    AssetValuationProposal,
    PropertyDetails,
    VehicleDetails,
)
from pfm.audit.application.services import AuditActor
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import Actor

METHODS = ("owner_valuation", "owner_market_quote")
PROPOSAL_DAYS = 90
ASSISTANT = "assistant"


def for_asset(asset: Asset, on: dt.date | None = None) -> CurrentValue:
    on = on or core.today()
    rows = [
        StatedValue(Decimal(v.value), v.method, v.source, v.value_date, i)
        for i, v in enumerate(AssetValuation.objects.filter(asset=asset).order_by("created_at"))
    ]
    cost = core.cost(asset) if asset.capitalised else None
    return current_value(
        rows,
        on=on,
        cost=cost,
        purchase_date=asset.purchase_date,
        rate_pct=asset_settings.rate_for(asset.category),
        stale_months=asset_settings.get_settings().valuation_stale_months,
    )


def value_json(cv: CurrentValue) -> dict[str, Any]:
    """The contract's CurrentValue: unknown is a flag with a reason, never a zero."""
    out: dict[str, Any] = {
        "unknown": not cv.known,
        "method": cv.method if cv.known else None,
        "label": {"depreciation_estimate": "Estimate"}.get(cv.method, "Your valuation")
        if cv.known
        else "Unknown",
        "source": cv.source,
        "value_date": cv.value_date.isoformat() if cv.value_date else None,
        "stale": cv.stale,
        "status": "Inferred" if cv.known else "Unknown",
    }
    if cv.known and cv.value is not None:
        out["value"] = {"amount": f"{cv.value:.2f}", "currency": "INR"}
    else:
        out["reason"] = cv.reason or "No value is known."
    return out


@transaction.atomic
def add_valuation(
    actor: Actor,
    audit: AuditActor,
    asset: Asset,
    value: Decimal,
    method: str,
    source: str,
    value_date: dt.date,
    document_id: uuid.UUID | None = None,
) -> AssetValuation:
    core.require_owner(actor)
    if method not in METHODS:
        raise Problem("A valuation is your own valuation or a market quote.")
    if value < 0:
        raise Problem("A value can't be negative.")
    if not source.strip():
        raise Problem("Say where the value comes from.")
    if value_date > core.today():
        raise Problem("The value date can't be in the future.")
    row = AssetValuation.objects.create(
        asset=asset,
        value=value,
        method=method,
        source=source.strip(),
        value_date=value_date,
        document_id=document_id,
        created_by=audit.actor_id,
    )
    audit_log.record(
        audit, "record", "asset_valuation", row.id, after={"value": str(value), "method": method}
    )
    return row  # type: ignore[no-any-return]


def history(asset: Asset) -> list[AssetValuation]:
    return list(AssetValuation.objects.filter(asset=asset).order_by("-value_date", "-created_at"))


def research_brief(actor: Actor, audit: AuditActor, asset: Asset) -> dict[str, Any]:
    """The closed field set the assistant may see: no serial, registration, holders, accounts or
    documents (FR-012a). Every brief served is audited."""
    brief: dict[str, Any] = {
        "asset_id": str(asset.id),
        "category": asset.category,
        "name": asset.name,
        "brand": asset.brand,
        "model": asset.model,
        "purchase_year": asset.purchase_date.year if asset.purchase_date else None,
        "currency": "INR",
    }
    vehicle = VehicleDetails.objects.filter(asset=asset).first()
    if vehicle:
        brief.update(
            fuel_type=vehicle.fuel_type,
            variant=vehicle.variant,
            manufacture_year=vehicle.manufacture_year,
            odometer_km=vehicle.odometer_km,
            registration_state_code=vehicle.registration_state_code,
        )
    prop = PropertyDetails.objects.filter(asset=asset).first()
    if prop:
        brief.update(
            property_type=prop.property_type,
            city=prop.city,
            locality=prop.locality,
            area_sqft=None if prop.area_sqft is None else f"{prop.area_sqft}",
        )
    audit_log.record(audit, "brief", "asset", asset.id, after={"fields": sorted(brief)})
    return brief


@transaction.atomic
def submit_proposal(
    audit: AuditActor,
    asset: Asset,
    value: Decimal,
    method_note: str,
    source: str,
    source_date: dt.date,
    principal: str,
) -> AssetValuationProposal:
    """The only thing the assistant can do: leave a pending proposal for a person to review."""
    if value < 0:
        raise Problem("A value can't be negative.")
    if not method_note.strip() or not source.strip():
        raise Problem("A proposal names its method and its source.")
    row = AssetValuationProposal.objects.create(
        asset=asset,
        proposed_value=value,
        method_note=method_note,
        source=source,
        source_date=source_date,
        submitted_by_principal=principal,
        created_by=audit.actor_id,
    )
    audit_log.record(
        audit,
        "propose",
        "asset_valuation_proposal",
        row.id,
        after={"value": str(value), "source": source},
    )
    return row  # type: ignore[no-any-return]


def expire_stale(on: dt.date | None = None) -> int:
    """Pending proposals older than 90 days expire (nightly task)."""
    on = on or core.today()
    cutoff = on - dt.timedelta(days=PROPOSAL_DAYS)
    rows = AssetValuationProposal.objects.filter(state="pending", created_at__date__lte=cutoff)
    count = 0
    for row in rows:
        row.state = "expired"
        row.save()
        count += 1
    return count


def get_proposal(actor: Actor, proposal_id: uuid.UUID) -> AssetValuationProposal:
    row = AssetValuationProposal.objects.filter(id=proposal_id).select_related("asset").first()
    if row is None:
        raise NotVisible("No such proposal.")
    core.get_asset(actor, row.asset_id)
    return row  # type: ignore[no-any-return]


@transaction.atomic
def accept(actor: Actor, audit: AuditActor, proposal: AssetValuationProposal) -> AssetValuation:
    if audit.actor_type != "user":
        raise Problem("Only a person can accept a proposal.", code="person_required")
    core.require_owner(actor)
    if proposal.state != "pending":
        raise Conflict("This proposal has already been decided.")
    proposal.state = "accepted"
    proposal.decided_by = actor.person_id
    proposal.decided_at = core.now()
    proposal.save()
    row = AssetValuation.objects.create(
        asset=proposal.asset,
        value=proposal.proposed_value,
        method="assistant_estimate",
        source=proposal.source,
        value_date=proposal.source_date,
        proposal_id=proposal.id,
        created_by=audit.actor_id,
    )
    audit_log.record(
        audit,
        "confirm",
        "asset_valuation_proposal",
        proposal.id,
        after={"valuation_id": str(row.id)},
    )
    return row  # type: ignore[no-any-return]


@transaction.atomic
def reject(actor: Actor, audit: AuditActor, proposal: AssetValuationProposal) -> None:
    if audit.actor_type != "user":
        raise Problem("Only a person can decide a proposal.", code="person_required")
    core.require_owner(actor)
    if proposal.state != "pending":
        raise Conflict("This proposal has already been decided.")
    proposal.state = "rejected"
    proposal.decided_by = actor.person_id
    proposal.decided_at = core.now()
    proposal.save()
    audit_log.record(
        audit, "resolve", "asset_valuation_proposal", proposal.id, after={"state": "rejected"}
    )
