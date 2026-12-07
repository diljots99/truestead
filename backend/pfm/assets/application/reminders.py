"""The dated feed F10 pulls (R10): warranty ends, AMC renewals, vehicle and property expiries.
Assets never push; obligations (F10) reads this and makes the reminders."""

from __future__ import annotations

import datetime as dt
from typing import Any

from pfm.assets.application import settings as asset_settings
from pfm.assets.application.vehicles import current_expiries
from pfm.assets.domain.reminders import reminder_date
from pfm.assets.infrastructure.models import Asset, AssetCover


def upcoming(start: dt.date, end: dt.date) -> list[dict[str, Any]]:
    """Items whose reminder date is on or before `end` and whose due date is on or after `start`."""
    cfg = asset_settings.get_settings()
    items: list[dict[str, Any]] = []
    covers = AssetCover.objects.filter(
        state="active",
        renewed_by_cover_id__isnull=True,
        end_date__isnull=False,
        asset__state__in=["active", "closing"],
    )
    for c in covers.select_related("asset"):
        lead = (
            c.reminder_lead_days
            if c.reminder_lead_days is not None
            else (cfg.amc_lead_days if c.kind == "amc" else cfg.warranty_lead_days)
        )
        assert c.end_date is not None
        if c.end_date >= start and reminder_date(c.end_date, lead) <= end:
            items.append(
                {
                    "kind": "amc_renewal" if c.kind == "amc" else "warranty_end",
                    "asset_id": str(c.asset_id),
                    "asset_name": c.asset.name,
                    "cover_id": str(c.id),
                    "due_date": c.end_date.isoformat(),
                    "remind_on": reminder_date(c.end_date, lead).isoformat(),
                    "lead_days": lead,
                    "renewal_cost": None if c.renewal_cost is None else f"{c.renewal_cost:.2f}",
                }
            )
    for a in Asset.objects.filter(
        state__in=["active", "closing"], category__in=["vehicle", "property"]
    ):
        for e in current_expiries(a):
            lead = (
                e.reminder_lead_days if e.reminder_lead_days is not None else cfg.expiry_lead_days
            )
            if e.due_date >= start and reminder_date(e.due_date, lead) <= end:
                items.append(
                    {
                        "kind": f"expiry_{e.kind}",
                        "asset_id": str(a.id),
                        "asset_name": a.name,
                        "expiry_id": str(e.id),
                        "due_date": e.due_date.isoformat(),
                        "remind_on": reminder_date(e.due_date, lead).isoformat(),
                        "lead_days": lead,
                    }
                )
    items.sort(key=lambda i: (i["due_date"], i["asset_name"]))
    return items
