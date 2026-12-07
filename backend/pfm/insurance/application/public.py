"""What insurance offers other modules (contracts/module-ports.md). Data is already restricted to
the caller's role; nothing here is advice."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from pfm.identity.application.membership import Actor
from pfm.insurance.application import access, coverage, settings, state, values
from pfm.insurance.application.ports import get_ports
from pfm.insurance.application.tax import premiums_for_tax  # noqa: F401  (offered to F14)
from pfm.insurance.domain import values as value_rules
from pfm.insurance.infrastructure.models import Policy, PolicyAsset, PremiumDue


def upcoming_premiums(actor: Actor, window: tuple[dt.date, dt.date]) -> list[dict[str, Any]]:
    """Dues in a window: date, amount, policy label and payer; never the policy number."""
    visible = {
        p.id: p
        for p in access.visible_policies(actor)
        if access.can_see_area(actor, p.id, "premiums")
    }
    rows = []
    for due in PremiumDue.objects.filter(
        policy_id__in=list(visible), due_date__range=window
    ).order_by("due_date"):
        if state.is_paid(due) or due.skipped_reason is not None:
            continue
        policy = visible[due.policy_id]
        rows.append(
            {
                "due_id": str(due.id),
                "policy_id": str(policy.id),
                "due_date": due.due_date,
                "amount": f"{due.amount:.2f}",
                "label": f"{policy.insurer_name} {policy.policy_type.replace('_', ' ')}",
            }
        )
    return rows


def cover_for_asset(actor: Actor, asset_id: uuid.UUID, as_of: dt.date) -> dict[str, Any]:
    """Linked active policies with insurer and end date, or the date the asset became uninsured."""
    visible = access.visible_policies(actor)
    linked = {a.policy_id for a in PolicyAsset.objects.filter(asset_id=asset_id)}
    cover = coverage.cover_policies([p for p in visible if p.id in linked], as_of)
    from pfm.insurance.domain import coverage as rules

    asset = get_ports().assets.get_asset(asset_id)
    result = rules.asset_cover(str(asset_id), asset.label if asset else "", cover, as_of)
    names = {str(p.id): p.insurer_name for p in visible}
    return {
        "insured": result.insured,
        "policies": [
            {"policy_id": pid, "insurer_name": names.get(pid)} for pid in result.policy_ids
        ],
        "until": result.until,
        "uninsured_since": result.uninsured_since,
    }


def policy_values(actor: Actor, as_of: dt.date) -> dict[str, Any]:
    """Latest stated value per savings policy for net worth; Unknown ones are listed."""
    known, unknown = [], []
    for p in access.visible_policies(actor):
        if p.treatment != "savings" or p.void_reason:
            continue
        stated = values.latest_on(p, as_of)
        if stated is None:
            unknown.append(str(p.id))
            continue
        stale = value_rules.is_stale(stated.as_of_date, as_of, settings.get().stale_value_months)
        known.append(
            {
                "policy_id": str(p.id),
                "amount": f"{stated.amount:.2f}",
                "as_of_date": stated.as_of_date,
                "source": stated.source,
                "stale": stale,
            }
        )
    return {"values": known, "unknown": unknown}


def coverage_summary(actor: Actor, today: dt.date) -> dict[str, Any]:
    """Read-only facts for the health score and the assistant: who is covered, what is uninsured."""
    view = coverage.view(actor, today)
    return {
        "people": [
            {
                "person_id": p["person_id"],
                "name": p["name"],
                "no_health_cover": p["no_health_cover"],
                "life_policies": len(p["life"]),
                "health_policies": len(p["health"]),
            }
            for p in view["people"]
        ],
        "uninsured_assets": [a["label"] for a in view["assets"] if not a["insured"]],
    }


__all__ = ["Policy"]
