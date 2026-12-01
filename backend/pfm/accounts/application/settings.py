"""SettingsService: how closely two entries must agree to be proposed as a transfer (R18)."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from django.db import transaction

from pfm.accounts.application import balances
from pfm.accounts.application.errors import OwnerOnly
from pfm.accounts.domain.matching import MatchSettings
from pfm.accounts.infrastructure.models import AccountSettings
from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.money import Money
from pfm.common.problems import Problem
from pfm.identity.application.membership import Actor

CURRENCY = "INR"


def get() -> AccountSettings:
    """The household's settings row, created with the defaults on first use."""
    row, _ = AccountSettings.objects.get_or_create(defaults={"updated_by": "system"})
    settings_row: AccountSettings = row
    return settings_row


def match_settings() -> MatchSettings:
    row = get()
    return MatchSettings(
        window_days=row.transfer_window_days,
        fee_tolerance_amount=Decimal(row.fee_tolerance_amount),
        fee_tolerance_pct=Decimal(row.fee_tolerance_pct),
    )


def settings_json(row: AccountSettings) -> dict[str, Any]:
    return {
        "transfer_window_days": row.transfer_window_days,
        "fee_tolerance_amount": balances.money_json(Money(row.fee_tolerance_amount, CURRENCY)),
        "fee_tolerance_pct": f"{Decimal(row.fee_tolerance_pct):.2f}",
        "fx_tolerance_pct": f"{Decimal(row.fx_tolerance_pct):.2f}",
    }


def _percent(value: Any, name: str) -> Decimal:
    try:
        number = Decimal(str(value))
    except InvalidOperation as exc:
        raise Problem(f"{name} must be a number like 1.5.") from exc
    if not number.is_finite() or number < 0 or number > 100:
        raise Problem(f"{name} must be between 0 and 100.")
    return number


@transaction.atomic
def update(
    actor: Actor,
    audit: AuditActor,
    *,
    transfer_window_days: int,
    fee_tolerance_amount: Money,
    fee_tolerance_pct: Any,
    fx_tolerance_pct: Any,
) -> AccountSettings:
    if not actor.is_owner:
        raise OwnerOnly("Only the household owner can change these settings.")
    if not 0 <= transfer_window_days <= 10:
        raise Problem("The matching window is between 0 and 10 days.")
    if fee_tolerance_amount.currency != CURRENCY or fee_tolerance_amount.amount < 0:
        raise Problem("The fee limit is an amount in rupees, zero or more.")
    row = get()
    before = settings_json(row)
    row.transfer_window_days = transfer_window_days
    row.fee_tolerance_amount = fee_tolerance_amount.amount
    row.fee_tolerance_pct = _percent(fee_tolerance_pct, "The fee percentage")
    row.fx_tolerance_pct = _percent(fx_tolerance_pct, "The exchange-rate tolerance")
    row.updated_by = audit.actor_id
    row.save()
    record_audit(
        audit, "update", "account_settings", row.id, before=before, after=settings_json(row)
    )
    return row
