"""Read side: the register, one asset, purchase candidates, coverage view, totals (US1, US3)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from pfm.assets.application import core, covers, fundings, holders, valuations
from pfm.assets.application import settings as asset_settings
from pfm.assets.application.register import SERIAL_PURPOSE
from pfm.assets.domain.capitalise import capitalisable_remaining
from pfm.assets.infrastructure.models import Asset, AssetCostComponent, AssetSettings
from pfm.common import fieldcrypt
from pfm.identity.application.membership import Actor
from pfm.ledger.application import assets_port


def m(value: Decimal | None) -> dict[str, str] | None:
    return None if value is None else {"amount": f"{Decimal(value):.2f}", "currency": "INR"}


def asset_json(
    asset: Asset, actor: Actor, on: dt.date | None = None, detail: bool = False
) -> dict[str, Any]:
    on = on or core.today()
    cost = core.cost(asset) if asset.capitalised else None
    cv = valuations.for_asset(asset, on)
    cov = covers.asset_coverage(asset, on)
    out: dict[str, Any] = {
        "id": str(asset.id),
        "name": asset.name,
        "category": asset.category,
        "brand": asset.brand,
        "model": asset.model,
        "state": asset.state,
        "capitalised": asset.capitalised,
        "serial_last4": asset.serial_last4,
        "purchase_date": asset.purchase_date.isoformat() if asset.purchase_date else None,
        "seller": asset.seller,
        "location_note": asset.location_note,
        "cost_source": asset.cost_source,
        "cost": m(cost),
        "my_cost": m(core.my_cost(asset, actor.person_id)) if asset.capitalised else None,
        "current_value": valuations.value_json(cv),
        "coverage": covers.coverage_json(cov),
        "acquired_for_person_id": str(asset.acquired_for_person_id)
        if asset.acquired_for_person_id
        else None,
        "replaced_by_asset_id": str(asset.replaced_by_asset_id)
        if asset.replaced_by_asset_id
        else None,
        "ledger_account_id": str(asset.ledger_account_id) if asset.ledger_account_id else None,
    }
    if detail:
        out.update(
            notes=asset.notes,
            holders=holders.holders_json(asset),
            fundings=fundings.fundings_json(asset),
            cost_components=[
                {"kind": c.kind, "amount": m(Decimal(c.amount)), "note": c.note}
                for c in AssetCostComponent.objects.filter(asset=asset)
            ],
            purchase_links=[
                {
                    "kind": link.kind,
                    "amount": m(Decimal(link.amount)),
                    "line_id": str(link.source_line_id) if link.source_line_id else None,
                    "entry_id": str(link.posting_entry_id),
                }
                for link in core.purchase_links(asset)
            ],
        )
    return out


def list_assets(actor: Actor, params: dict[str, str]) -> dict[str, Any]:
    qs = Asset.objects.all().order_by("name", "created_at")
    if params.get("category"):
        qs = qs.filter(category=params["category"])
    state = params.get("state")
    qs = qs.filter(state=state) if state else qs.exclude(state="closed")
    serial = params.get("serial")
    if serial:
        qs = qs.filter(serial_blind_index=fieldcrypt.blind_index(SERIAL_PURPOSE, serial))
    q = (params.get("q") or "").strip().lower()
    rows = [a for a in qs if core.can_see(actor, a)]
    if q:
        rows = [
            a
            for a in rows
            if q in " ".join(filter(None, [a.name, a.brand, a.model, a.seller])).lower()
        ]
    on = core.today()
    items = [asset_json(a, actor, on) for a in rows]
    total_cost = sum((Decimal(i["cost"]["amount"]) for i in items if i["cost"]), start=Decimal(0))
    known = [i for i in items if not i["current_value"]["unknown"]]
    unknown = len(items) - len(known)
    total_value = sum(
        (Decimal(i["current_value"]["value"]["amount"]) for i in known), start=Decimal(0)
    )
    return {
        "items": items,
        "totals": {
            "cost": m(total_cost),
            "value": m(total_value),
            "unknown_value_count": unknown,
            "note": "Total value excludes assets whose value is unknown." if unknown else "",
        },
    }


def purchase_candidates(
    actor: Actor, q: str | None = None, limit: int = 100
) -> list[dict[str, Any]]:
    out = []
    for line in assets_port.purchase_lines(actor, limit=limit * 3):
        free = capitalisable_remaining(line.amount, [core.linked_to_line(line.line_id)])
        if free <= 0:
            continue
        if q and q.lower() not in line.description.lower():
            continue
        out.append(
            {
                "line_id": str(line.line_id),
                "entry_id": str(line.entry_id),
                "date": line.entry_date.isoformat(),
                "description": line.description,
                "amount": m(line.amount),
                "remaining": m(free),
                "category": line.category_name,
                "from_loan": line.is_pending,
            }
        )
        if len(out) >= limit:
            break  # pragma: no cover
    return out


def coverage_view(actor: Actor, params: dict[str, str]) -> dict[str, Any]:
    on = core.today()
    cfg: AssetSettings = asset_settings.get_settings()
    items = []
    for a in Asset.objects.exclude(state="closed").order_by("name"):
        if not core.can_see(actor, a):
            continue  # pragma: no cover
        cov = covers.asset_coverage(a, on)
        if params.get("status") and cov.status != params["status"]:
            continue
        items.append(
            {
                "asset_id": str(a.id),
                "name": a.name,
                "category": a.category,
                **covers.coverage_json(cov),
            }
        )
    due = [i for i in items if i["status"] == "expiring"]
    return {"items": items, "due_soon": due, "expiring_window_days": cfg.expiring_window_days}


def one(actor: Actor, asset_id: uuid.UUID) -> dict[str, Any]:
    return asset_json(core.get_asset(actor, asset_id), actor, detail=True)
