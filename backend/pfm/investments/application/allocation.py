"""Allocation by asset class and drift from the owner's target (FR-025, FR-026).

Percentages use largest remainder so they add up to 100.00 exactly. Unvalued holdings are listed
apart and never counted as zero. Drift is information, in points and rupees, with no advice.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Mapping
from decimal import Decimal
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.shares import held_by_others
from pfm.identity.application.membership import Actor
from pfm.investments.application import holdings as holdings_service
from pfm.investments.application import portfolio, shares
from pfm.investments.application.errors import InvalidHolding
from pfm.investments.domain import allocation as alloc
from pfm.investments.infrastructure.models import AllocationSplit, Holding, TargetAllocation

HUNDRED = Decimal(100)


def _target(as_of: dt.date) -> tuple[dt.date | None, dict[str, Decimal]]:
    rows = TargetAllocation.objects.filter(effective_from__lte=as_of)
    latest = max((r.effective_from for r in rows), default=None)
    return latest, {r.asset_class: r.percent for r in rows if r.effective_from == latest}


def allocation_view(
    actor: Actor, as_of: dt.date, view: str = "responsibility", deposits: Any = None
) -> dict[str, Any]:
    if view not in ("responsibility", "legal"):
        raise InvalidHolding("The view is responsibility or legal.")
    values: dict[str, Decimal] = {}
    unvalued: list[dict[str, str]] = []
    held_elsewhere: list[str] = []
    notes: dict[str, str] = {}
    for holding in holdings_service.visible_holdings(actor, include_closed=False):
        hv = portfolio.view_of(holding, as_of)
        if hv.value_inr is None:
            unvalued.append({"id": str(holding.id), "display_name": holding.display_name})
            continue
        current = shares.shares_for(holding, as_of)
        pct = portfolio.my_share(holding, actor.person_id, view, as_of)
        if held_by_others(current, actor.person_id):
            held_elsewhere.append(str(holding.id))
        mine = hv.value_inr * pct / HUNDRED if current else hv.value_inr
        parts = portfolio.splits_for(holding, as_of) or {hv.asset_class: HUNDRED}
        for cls, share_pct in parts.items():
            values[cls] = values.get(cls, Decimal(0)) + mine * share_pct / HUNDRED
        if hv.class_note:
            notes[str(holding.id)] = hv.class_note
    for item in deposits or []:
        values["deposits"] = values.get("deposits", Decimal(0)) + item.value.amount
    percents = alloc.percentages(values)
    total = sum((v for v in values.values() if v > 0), Decimal(0))
    _, target = _target(as_of)
    return {
        "as_of": as_of.isoformat(),
        "view": view,
        "total": {"amount": f"{total.quantize(Decimal('0.01')):f}", "currency": "INR"},
        "classes": [
            {
                "asset_class": cls,
                "value": {
                    "amount": f"{values[cls].quantize(Decimal('0.01')):f}",
                    "currency": "INR",
                },
                "percent": f"{pct:f}",
            }
            for cls, pct in sorted(percents.items(), key=lambda kv: -kv[1])
        ],
        "unvalued": unvalued,
        "held_in_others_name": held_elsewhere,
        "class_notes": notes,
        "target": {k: f"{v:f}" for k, v in target.items()},
        "drift": [
            {
                "asset_class": d.asset_class,
                "actual_percent": f"{d.actual_percent:f}",
                "target_percent": f"{d.target_percent:f}",
                "points": f"{d.points:f}",
                "rupees": f"{d.rupees:f}",
            }
            for d in alloc.drift(values, target, total)
        ]
        if target
        else [],
    }


@transaction.atomic
def set_target(audit: AuditActor, effective_from: dt.date, parts: Mapping[str, Decimal]) -> None:
    try:
        alloc.validate_split(parts)
    except ValueError as exc:
        raise InvalidHolding(str(exc)) from exc
    if TargetAllocation.objects.filter(effective_from=effective_from).exists():
        raise InvalidHolding("A target already starts on that date. Choose another date.")
    for cls, percent in parts.items():
        TargetAllocation.objects.create(
            effective_from=effective_from,
            asset_class=cls,
            percent=percent,
            created_by=audit.actor_id,
        )
    record_audit(
        audit,
        "target_change",
        "investment_target",
        effective_from.isoformat(),
        after={
            "effective_from": effective_from.isoformat(),
            "parts": {k: f"{v:f}" for k, v in parts.items()},
        },
    )


@transaction.atomic
def set_split(
    audit: AuditActor, holding: Holding, effective_from: dt.date, parts: Mapping[str, Decimal]
) -> None:
    """Split a hybrid fund across classes for allocation (R9)."""
    try:
        alloc.validate_split(parts)
    except ValueError as exc:
        raise InvalidHolding(str(exc)) from exc
    if AllocationSplit.objects.filter(holding=holding, effective_from=effective_from).exists():
        raise InvalidHolding("A split already starts on that date. Choose another date.")
    for cls, percent in parts.items():
        AllocationSplit.objects.create(
            holding=holding,
            effective_from=effective_from,
            asset_class=cls,
            percent=percent,
            created_by=audit.actor_id,
        )
    record_audit(
        audit,
        "allocation_split",
        "investment_holding",
        holding.id,
        after={
            "effective_from": effective_from.isoformat(),
            "parts": {k: f"{v:f}" for k, v in parts.items()},
        },
    )


def holding_uuid(value: str) -> uuid.UUID:
    return uuid.UUID(value)
