"""Warranties, extended warranties and AMCs: covers, payment links, renewals, visits (US3)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from django.db import transaction

from pfm.assets.application import audit as audit_log
from pfm.assets.application import core
from pfm.assets.application import settings as asset_settings
from pfm.assets.domain.coverage import Coverage, CoverRow, coverage
from pfm.assets.infrastructure.models import AmcVisit, Asset, AssetCover, AssetCoverPayment
from pfm.audit.application.services import AuditActor
from pfm.common.problems import NotVisible, Problem
from pfm.identity.application.membership import Actor
from pfm.ledger.application import assets_port

KINDS = ("manufacturer_warranty", "extended_warranty", "amc")


def get_cover(actor: Actor, cover_id: uuid.UUID) -> AssetCover:
    cover = AssetCover.objects.filter(id=cover_id).select_related("asset").first()
    if cover is None:
        raise NotVisible("No such cover.")
    core.get_asset(actor, cover.asset_id)
    return cover  # type: ignore[no-any-return]


def _money(value: Any, field: str) -> Decimal | None:
    if value in (None, ""):
        return None
    try:
        out = Decimal(str(value))
    except Exception as exc:
        raise Problem(f"{field} isn't a number.") from exc
    if out < 0:
        raise Problem(f"{field} can't be negative.")
    return out


def default_start(asset: Asset, kind: str) -> dt.date | None:
    """An extended warranty starts when the manufacturer's cover ends."""
    if kind != "extended_warranty":
        return None
    ends = [
        c.end_date
        for c in AssetCover.objects.filter(
            asset=asset, kind="manufacturer_warranty", state="active"
        )
        if c.end_date
    ]
    return max(ends) + dt.timedelta(days=1) if ends else None


@transaction.atomic
def create(actor: Actor, audit: AuditActor, asset: Asset, data: dict[str, Any]) -> AssetCover:
    core.require_owner(actor)
    kind = data.get("kind")
    if kind not in KINDS:
        raise Problem("A cover is a manufacturer warranty, an extended warranty or an AMC.")
    if not str(data.get("provider", "")).strip():
        raise Problem("Say who provides the cover.")
    start = data.get("start_date") or default_start(asset, kind) or asset.purchase_date
    if start is None:
        raise Problem("Enter the date the cover starts.")
    end = data.get("end_date")
    if end is not None and end < start:
        raise Problem("The cover can't end before it starts.")
    visits, renewal = data.get("visits_included"), _money(data.get("renewal_cost"), "Renewal cost")
    if kind != "amc" and (visits is not None or renewal is not None):
        raise Problem("Visits and a renewal cost belong to an AMC.")
    if visits is not None and (not isinstance(visits, int) or visits < 0):
        raise Problem("Visits included must be a whole number, zero or more.")
    cover = AssetCover.objects.create(
        asset=asset,
        kind=kind,
        provider=str(data["provider"]).strip(),
        start_date=start,
        end_date=end,
        coverage_notes=data.get("coverage_notes"),
        claim_contact=data.get("claim_contact"),
        cost=_money(data.get("cost"), "Cost"),
        visits_included=visits,
        renewal_cost=renewal,
        reminder_lead_days=data.get("reminder_lead_days"),
        created_by=audit.actor_id,
    )
    audit_log.record(
        audit, "create", "asset_cover", cover.id, after={"kind": kind, "end_date": str(end)}
    )
    return cover  # type: ignore[no-any-return]


@transaction.atomic
def edit(actor: Actor, audit: AuditActor, cover: AssetCover, data: dict[str, Any]) -> AssetCover:
    core.require_owner(actor)
    before = {"end_date": str(cover.end_date), "state": cover.state}
    for name in ("provider", "coverage_notes", "claim_contact", "reminder_lead_days"):
        if name in data:
            setattr(cover, name, data[name])
    for name in ("start_date", "end_date"):
        if name in data:
            setattr(cover, name, data[name])
    if "cost" in data:
        cover.cost = _money(data["cost"], "Cost")
    if "renewal_cost" in data:
        if cover.kind != "amc" and data["renewal_cost"] is not None:
            raise Problem("A renewal cost belongs to an AMC.")
        cover.renewal_cost = _money(data["renewal_cost"], "Renewal cost")
    if "visits_included" in data:
        if cover.kind != "amc" and data["visits_included"] is not None:
            raise Problem("Visits belong to an AMC.")
        cover.visits_included = data["visits_included"]
    if data.get("state") in ("active", "cancelled"):
        cover.state = data["state"]
    if cover.end_date is not None and cover.end_date < cover.start_date:
        raise Problem("The cover can't end before it starts.")
    cover.save()
    audit_log.record(
        audit,
        "record",
        "asset_cover",
        cover.id,
        before=before,
        after={"end_date": str(cover.end_date), "state": cover.state},
    )
    return cover


@transaction.atomic
def renew(
    actor: Actor, audit: AuditActor, cover: AssetCover, new_end: dt.date, cost: Any = None
) -> AssetCover:
    core.require_owner(actor)
    if cover.state != "active" or cover.renewed_by_cover_id:
        raise Problem("Only a running cover that hasn't been renewed can be renewed.")
    start = (cover.end_date + dt.timedelta(days=1)) if cover.end_date else core.today()
    if new_end < start:
        raise Problem("The renewal must end after the current cover.")
    new = AssetCover.objects.create(
        asset=cover.asset,
        kind=cover.kind,
        provider=cover.provider,
        start_date=start,
        end_date=new_end,
        coverage_notes=cover.coverage_notes,
        claim_contact=cover.claim_contact,
        cost=_money(cost, "Cost"),
        visits_included=cover.visits_included,
        renewal_cost=cover.renewal_cost,
        reminder_lead_days=cover.reminder_lead_days,
        created_by=audit.actor_id,
    )
    cover.renewed_by_cover_id = new.id
    cover.save()
    audit_log.record(
        audit,
        "record",
        "asset_cover",
        new.id,
        after={"renews": str(cover.id), "end_date": str(new_end)},
    )
    return new  # type: ignore[no-any-return]


@transaction.atomic
def link_payment(
    actor: Actor,
    audit: AuditActor,
    cover: AssetCover,
    entry_id: uuid.UUID,
    line_id: uuid.UUID | None = None,
) -> AssetCoverPayment:
    """The cost stays spending: this only links the payment to the cover (US3 scenario 4)."""
    core.require_owner(actor)
    if line_id is not None:
        entry_id = assets_port.get_line(actor, line_id).entry_id
    elif not assets_port.entry_exists(actor, entry_id):
        raise NotVisible("No such transaction.")
    row, created = AssetCoverPayment.objects.get_or_create(
        cover=cover, entry_id=entry_id, defaults={"line_id": line_id, "created_by": audit.actor_id}
    )
    if created:
        audit_log.record(
            audit, "link", "asset_cover_payment", row.id, after={"entry_id": str(entry_id)}
        )
    return row  # type: ignore[no-any-return]


@transaction.atomic
def log_visit(
    actor: Actor,
    audit: AuditActor,
    cover: AssetCover,
    visit_date: dt.date,
    note: str | None,
    status: str = "done",
) -> AmcVisit:
    core.require_owner(actor)
    if cover.kind != "amc":
        raise Problem("Visits are logged on an AMC.")
    if status not in ("done", "cancelled"):
        raise Problem("A visit is done or cancelled.")
    row = AmcVisit.objects.create(
        cover=cover, visit_date=visit_date, note=note, status=status, created_by=audit.actor_id
    )
    audit_log.record(
        audit,
        "record",
        "asset_amc_visit",
        row.id,
        after={"date": str(visit_date), "status": status},
    )
    return row  # type: ignore[no-any-return]


def visits_summary(cover: AssetCover) -> dict[str, Any] | None:
    if cover.kind != "amc":
        return None
    used = AmcVisit.objects.filter(cover=cover, status="done").count()
    included = cover.visits_included
    remaining = None if included is None else max(0, included - used)
    extra = 0 if included is None else max(0, used - included)
    return {"included": included, "used": used, "remaining": remaining, "extra": extra}


def asset_coverage(asset: Asset, on: dt.date | None = None) -> Coverage:
    on = on or core.today()
    rows = [
        CoverRow(c.kind, c.provider, c.start_date, c.end_date, c.state)
        for c in AssetCover.objects.filter(asset=asset)
    ]
    return coverage(rows, on, asset_settings.get_settings().expiring_window_days)


def coverage_json(cov: Coverage) -> dict[str, Any]:
    return {
        "status": cov.status if cov.status != "none" else "unknown",
        "text": cov.chain,
        "covered_until": cov.next_end.isoformat() if cov.next_end else None,
        "has_cover": cov.status != "none",
    }


def cover_json(cover: AssetCover) -> dict[str, Any]:
    return {
        "id": str(cover.id),
        "asset_id": str(cover.asset_id),
        "kind": cover.kind,
        "provider": cover.provider,
        "start_date": cover.start_date.isoformat(),
        "end_date": cover.end_date.isoformat() if cover.end_date else None,
        "coverage_notes": cover.coverage_notes,
        "claim_contact": cover.claim_contact,
        "cost": None
        if cover.cost is None
        else {"amount": f"{Decimal(cover.cost):.2f}", "currency": "INR"},
        "renewal_cost": None
        if cover.renewal_cost is None
        else {"amount": f"{Decimal(cover.renewal_cost):.2f}", "currency": "INR"},
        "visits": visits_summary(cover),
        "state": cover.state,
        "renewed_by_cover_id": str(cover.renewed_by_cover_id)
        if cover.renewed_by_cover_id
        else None,
        "payments": [str(p.entry_id) for p in AssetCoverPayment.objects.filter(cover=cover)],
    }


def covers_of(asset: Asset) -> list[AssetCover]:
    return list(AssetCover.objects.filter(asset=asset).order_by("start_date", "created_at"))
