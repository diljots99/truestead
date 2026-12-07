"""Household asset settings and depreciation overrides (T016, T037a)."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from django.db import transaction

from pfm.assets.application import audit as audit_log
from pfm.assets.application import core
from pfm.assets.domain import reference
from pfm.assets.infrastructure.models import AssetSettings, DepreciationOverride
from pfm.audit.application.services import AuditActor
from pfm.common.problems import Problem
from pfm.identity.application.membership import Actor
from pfm.ledger.application import assets_port

INT_FIELDS = (
    "warranty_lead_days",
    "amc_lead_days",
    "expiry_lead_days",
    "expiring_window_days",
    "valuation_stale_months",
)


def get_settings() -> AssetSettings:
    row = AssetSettings.objects.first()
    if row is None:
        row = AssetSettings.objects.create()
    if not row.categories_resolved:
        # first use: the starter tree's durable nodes; empty (with a prompt) when none exist
        row.durable_category_ids = [str(c) for c in assets_port.ensure_durable_categories()]
        row.categories_resolved = True
        row.save()
    return row  # type: ignore[no-any-return]


def overrides() -> dict[str, Decimal]:
    return {o.category: Decimal(o.rate_pct) for o in DepreciationOverride.objects.all()}


def rate_for(category: str) -> Decimal | None:
    """The household's rate, else the shared default, else None (no rate: value unknown)."""
    own = overrides()
    if category in own:
        return own[category]
    return reference.default_rate(category)


def rates() -> dict[str, Decimal | None]:
    return {c: rate_for(c) for c in reference.CATEGORIES}


def durable_ids() -> set[uuid.UUID]:
    return {uuid.UUID(str(x)) for x in get_settings().durable_category_ids}


@transaction.atomic
def update(actor: Actor, audit: AuditActor, data: dict[str, Any]) -> AssetSettings:
    core.require_owner(actor)
    row = get_settings()
    before = settings_json(row)
    if "capitalisation_threshold" in data:
        try:
            value = Decimal(str(data["capitalisation_threshold"]))
        except Exception as exc:
            raise Problem("The threshold isn't a number.") from exc
        if value <= 0:
            raise Problem("The threshold must be above zero.")
        row.capitalisation_threshold = value
    for name in INT_FIELDS:
        if name in data:
            value_i = data[name]
            if not isinstance(value_i, int) or isinstance(value_i, bool) or value_i < 0:
                raise Problem(f"{name.replace('_', ' ').capitalize()} must be a whole number.")
            setattr(row, name, value_i)
    if "durable_category_ids" in data:
        row.durable_category_ids = [str(uuid.UUID(str(x))) for x in data["durable_category_ids"]]
    row.save()
    for category, rate in (data.get("depreciation_rates") or {}).items():
        if category not in reference.CATEGORIES:
            raise Problem(f"'{category}' isn't a kind of asset.")
        if category == "property":
            raise Problem("Property isn't depreciated here.")
        if rate is None:
            DepreciationOverride.objects.filter(category=category).delete()
            continue
        value_r = Decimal(str(rate))
        if not Decimal(0) <= value_r < Decimal(100):
            raise Problem("A yearly rate must be at least 0 and below 100.")
        DepreciationOverride.objects.update_or_create(
            category=category, defaults={"rate_pct": value_r}
        )
    audit_log.record(
        audit, "change_settings", "asset_settings", row.id, before=before, after=settings_json(row)
    )
    return row


def settings_json(row: AssetSettings) -> dict[str, Any]:
    return {
        "capitalisation_threshold": {
            "amount": f"{Decimal(row.capitalisation_threshold):.2f}",
            "currency": "INR",
        },
        "durable_category_ids": list(row.durable_category_ids),
        "warranty_lead_days": row.warranty_lead_days,
        "amc_lead_days": row.amc_lead_days,
        "expiry_lead_days": row.expiry_lead_days,
        "expiring_window_days": row.expiring_window_days,
        "valuation_stale_months": row.valuation_stale_months,
        "depreciation_rates": {k: (None if v is None else f"{v}") for k, v in rates().items()},
    }
