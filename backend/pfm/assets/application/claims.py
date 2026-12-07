"""Warranty and AMC claims with status events (US4). The current status is the latest event."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from django.db import transaction

from pfm.assets.application import audit as audit_log
from pfm.assets.application import core
from pfm.assets.infrastructure.models import Asset, AssetClaim, AssetClaimEvent, AssetCover
from pfm.audit.application.services import AuditActor
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.documents.application import links as doc_links
from pfm.identity.application.membership import Actor
from pfm.ledger.application import assets_port

TRANSITIONS = {"open": {"resolved", "rejected"}, "rejected": {"open"}, "resolved": set()}


def allowed(current: str, new: str) -> bool:
    return new in TRANSITIONS.get(current, set())


def get_claim(actor: Actor, claim_id: uuid.UUID) -> AssetClaim:
    claim = AssetClaim.objects.filter(id=claim_id).select_related("asset").first()
    if claim is None:
        raise NotVisible("No such claim.")
    core.get_asset(actor, claim.asset_id)
    return claim  # type: ignore[no-any-return]


@transaction.atomic
def create(actor: Actor, audit: AuditActor, asset: Asset, data: dict[str, Any]) -> AssetClaim:
    core.require_owner(actor)
    issue = str(data.get("issue", "")).strip()
    if not issue:
        raise Problem("Describe the problem.")
    cover = None
    if data.get("cover_id"):
        cover = AssetCover.objects.filter(id=data["cover_id"], asset=asset).first()
        if cover is None:
            raise NotVisible("No such cover on this asset.")
    claim_date = data.get("claim_date") or core.today()
    cost = data.get("cost_borne")
    cost_entry = data.get("cost_entry_id")
    if cost_entry and not assets_port.entry_exists(actor, cost_entry):
        raise NotVisible("No such transaction.")
    claim = AssetClaim.objects.create(
        asset=asset,
        cover=cover,
        claim_date=claim_date,
        issue=issue,
        reference=data.get("reference"),
        cost_borne=None if cost in (None, "") else Decimal(str(cost)),
        cost_entry_id=cost_entry,
        created_by=audit.actor_id,
    )
    AssetClaimEvent.objects.create(
        claim=claim, status="open", note="Claim logged", created_by=audit.actor_id
    )
    audit_log.record(audit, "create", "asset_claim", claim.id, after={"issue": issue})
    return claim  # type: ignore[no-any-return]


@transaction.atomic
def add_event(
    actor: Actor, audit: AuditActor, claim: AssetClaim, status: str, note: str | None
) -> AssetClaimEvent:
    core.require_owner(actor)
    if not allowed(claim.status, status):
        raise Conflict(f"A {claim.status} claim can't move to {status}.", code="invalid_transition")
    event = AssetClaimEvent.objects.create(
        claim=claim, status=status, note=note, created_by=audit.actor_id
    )
    claim.status = status
    claim.save()
    audit_log.record(
        audit,
        "record",
        "asset_claim_event",
        event.id,
        after={"claim": str(claim.id), "status": status},
    )
    return event  # type: ignore[no-any-return]


def documents_needed(claim: AssetClaim) -> list[str]:
    """The paperwork a claim usually needs, with the gaps named (invoice, warranty card)."""
    gaps = []
    if not doc_links.for_target("asset", claim.asset_id):
        gaps.append("Invoice: not attached to the asset yet")
    if claim.cover_id and not doc_links.for_target("asset_cover", claim.cover_id):
        gaps.append("Warranty card: not attached to the cover yet")
    return gaps


def claim_json(claim: AssetClaim) -> dict[str, Any]:
    events = AssetClaimEvent.objects.filter(claim=claim).order_by("recorded_at", "created_at")
    return {
        "id": str(claim.id),
        "asset_id": str(claim.asset_id),
        "cover_id": str(claim.cover_id) if claim.cover_id else None,
        "claim_date": claim.claim_date.isoformat(),
        "issue": claim.issue,
        "reference": claim.reference,
        "status": claim.status,
        "cost_borne": None
        if claim.cost_borne is None
        else {"amount": f"{Decimal(claim.cost_borne):.2f}", "currency": "INR"},
        "cost_entry_id": str(claim.cost_entry_id) if claim.cost_entry_id else None,
        "events": [
            {"status": e.status, "note": e.note, "recorded_at": e.recorded_at.isoformat()}
            for e in events
        ],
        "documents_needed": documents_needed(claim),
    }


def claims_of(asset: Asset) -> list[AssetClaim]:
    return list(AssetClaim.objects.filter(asset=asset).order_by("-claim_date", "-created_at"))


def _unused(_: dt.date) -> None:  # keeps the datetime import honest for typing helpers
    return None
