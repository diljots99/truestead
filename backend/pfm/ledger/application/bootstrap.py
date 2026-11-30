"""Per-household ledger bootstrap: system accounts (T034) and, from US1, the starter categories."""

from __future__ import annotations

import uuid

from django.db import transaction

from pfm.ledger.domain.system_accounts import SYSTEM_ACCOUNTS
from pfm.ledger.infrastructure.models import LedgerAccount

__all__ = ["SYSTEM_ACCOUNTS", "bootstrap_household", "register_bootstrap_step"]

_extra_steps: list[object] = []


def register_bootstrap_step(step: object) -> None:
    _extra_steps.append(step)


@transaction.atomic
def bootstrap_household(tenant_id: uuid.UUID, currency: str = "INR") -> None:
    """Idempotent: safe to run again for an existing household."""
    for code, name, type_ in SYSTEM_ACCOUNTS:
        LedgerAccount.objects.get_or_create(
            code=code,
            defaults={"name": name, "type": type_, "currency": currency, "is_system": True},
        )
    for step in _extra_steps:
        step(tenant_id)  # type: ignore[operator]
