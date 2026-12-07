# mypy: disable-error-code="no-any-return"
"""Growth-rate assumptions and settings (T016, T020, research R7).

Rates are append-only: a change adds a row with its effective date; the latest row on or before
a date applies. Defaults are per-tenant data (Principle XI), seeded on first use.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal, InvalidOperation
from typing import Any

from django.db import transaction

from pfm.goals.application import audit as audit_log
from pfm.goals.application.context import Caller, today
from pfm.goals.application.errors import NotAllowed, Problem
from pfm.goals.domain.types import ASSET_TYPES, DEFAULT_RATES
from pfm.goals.infrastructure import models as m

SEED_DATE = dt.date(2000, 1, 1)
MIN_RATE = Decimal("-0.5")
MAX_RATE = Decimal(1)


def ensure_defaults() -> m.GoalSettings:
    """Insert the default settings row and rate rows for this household if missing."""
    settings, _ = m.GoalSettings.objects.get_or_create(tenant_id=_tenant(), defaults={})
    if not m.GoalRateAssumption.objects.exists():
        for asset, rate in DEFAULT_RATES.items():
            m.GoalRateAssumption.objects.create(
                asset_type=asset, annual_rate=rate, effective_from=SEED_DATE
            )
    return settings


def _tenant() -> Any:
    from pfm.common.tenancy import current_tenant_id

    return current_tenant_id()


def settings() -> m.GoalSettings:
    return ensure_defaults()


def household_rates(as_of: dt.date) -> dict[str, Decimal]:
    """The rate in force per asset type on a date."""
    ensure_defaults()
    rates: dict[str, Decimal] = {}
    rows = m.GoalRateAssumption.objects.filter(effective_from__lte=as_of).order_by(
        "effective_from", "created_at", "id"
    )
    for row in rows:
        rates[row.asset_type] = row.annual_rate
    for asset in ASSET_TYPES:
        rates.setdefault(asset, DEFAULT_RATES[asset])
    return rates


def parse_rate(raw: Any, name: str) -> Decimal:
    try:
        value = Decimal(str(raw))
    except (InvalidOperation, ValueError) as exc:
        raise Problem(f"{name} must be a number like 0.10 for 10%.") from exc
    if not value.is_finite() or value < MIN_RATE or value > MAX_RATE:
        raise Problem(f"{name} must be between -0.5 and 1 (that is -50% to 100%).")
    return value


def rates_view(as_of: dt.date) -> list[dict[str, str]]:
    ensure_defaults()
    rows = m.GoalRateAssumption.objects.filter(effective_from__lte=as_of)
    current = household_rates(as_of)
    effective = {}
    for row in rows.order_by("effective_from", "created_at", "id"):
        effective[row.asset_type] = row.effective_from
    return [
        {
            "asset_type": asset,
            "annual_rate": f"{current[asset]:f}",
            "effective_from": effective.get(asset, SEED_DATE).isoformat(),
        }
        for asset in ASSET_TYPES
    ]


@transaction.atomic
def update_rates(caller: Caller, rates: dict[str, Any], effective_from: dt.date | None) -> None:
    if not caller.is_owner:
        raise NotAllowed("Only the household owner can change the growth-rate assumptions.")
    day = effective_from or today()
    if not rates:
        raise Problem("Send at least one rate to change.")
    before = household_rates(day)
    for asset, raw in rates.items():
        if asset not in ASSET_TYPES:
            raise Problem(f"{asset} is not an asset type.")
        value = parse_rate(raw, asset)
        m.GoalRateAssumption.objects.create(
            asset_type=asset, annual_rate=value, effective_from=day, created_by=caller.actor_label
        )
        audit_log.audit(
            caller.audit,
            "rate_assumption_change",
            "goal_rate_assumption",
            asset,
            before={"annual_rate": f"{before[asset]:f}"},
            after={"annual_rate": f"{value:f}", "effective_from": day.isoformat()},
        )


SETTING_RANGES = {
    "default_emergency_months": (1, 36),
    "average_window_months": (1, 24),
    "min_history_months": (1, 12),
}


@transaction.atomic
def update_settings(caller: Caller, values: dict[str, Any]) -> m.GoalSettings:
    if not caller.is_owner:
        raise NotAllowed("Only the household owner can change these settings.")
    row = ensure_defaults()
    before = {k: getattr(row, k) for k in SETTING_RANGES}
    for name, raw in values.items():
        low, high = SETTING_RANGES[name]
        try:
            number = int(raw)
        except (TypeError, ValueError) as exc:
            raise Problem(f"{name} must be a whole number.") from exc
        if not low <= number <= high:
            raise Problem(f"{name} must be between {low} and {high}.")
        setattr(row, name, number)
    row.save()
    audit_log.audit(
        caller.audit,
        "settings_change",
        "goal_settings",
        row.id,
        before=before,
        after={k: getattr(row, k) for k in SETTING_RANGES},
    )
    return row
