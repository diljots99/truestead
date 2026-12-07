"""The feed net worth (F07) reads: per asset value or unknown, cost, revaluation (FR-013, FR-014).
Unknown is listed and never summed as zero or as cost."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from pfm.assets.application import core, valuations
from pfm.assets.infrastructure.models import Asset
from pfm.common import shares as share_rules
from pfm.common.money import Money
from pfm.identity.application.membership import Actor


def values(
    actor: Actor, as_of: dt.date | None = None, basis: str = "responsibility"
) -> dict[str, Any]:
    on = as_of or core.today()
    rows, unknown = [], []
    total_value = total_cost = Decimal(0)
    for a in Asset.objects.exclude(state="closed").order_by("name"):
        if not core.can_see(actor, a) or not a.capitalised:
            continue
        cost = core.cost(a)
        cv = valuations.for_asset(a, on)
        shares = core.shares_of(a, on)
        pct = share_rules.my_pct(shares, actor.person_id, basis) if shares else Decimal(100)
        item: dict[str, Any] = {
            "asset_id": str(a.id),
            "name": a.name,
            "category": a.category,
            "my_pct": f"{pct}",
            "cost": f"{cost:.2f}",
            "value": None if cv.value is None else f"{cv.value:.2f}",
            "method": cv.method,
            "stale": cv.stale,
            "revaluation": None if cv.value is None else f"{cv.value - cost:.2f}",
        }
        rows.append(item)
        if cv.value is None:
            unknown.append({"asset_id": str(a.id), "name": a.name, "reason": cv.reason})
        else:
            total_value += cv.value
        total_cost += cost
    _ = (share_rules, Money)
    return {
        "as_of": on.isoformat(),
        "items": rows,
        "unknown": unknown,
        "total_value_known": f"{total_value:.2f}",
        "total_cost": f"{total_cost:.2f}",
        "unknown_count": len(unknown),
    }
