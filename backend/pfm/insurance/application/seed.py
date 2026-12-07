"""Per-household settings and the rule-of-thumb coverage rules (FR-016a, research R11, R19)."""

from __future__ import annotations

import json
import uuid
from decimal import Decimal
from pathlib import Path

from pfm.identity.application.membership import on_household_created
from pfm.insurance.infrastructure.models import CoverageRule, InsuranceSettings

REFERENCE = Path(__file__).resolve().parents[1] / "infrastructure" / "reference"


def load_rules() -> list[dict[str, str]]:
    with (REFERENCE / "rules_of_thumb_v1.json").open(encoding="utf-8") as handle:
        return json.load(handle)["rules"]  # type: ignore[no-any-return]


def seed_household(tenant_id: uuid.UUID | None = None) -> None:
    """Idempotent: the settings row and the offered rules, editable afterwards."""
    InsuranceSettings.objects.get_or_create(
        defaults={"renewal_reminder_days": [30, 7]}, tenant_id=_tenant(tenant_id)
    )
    if not CoverageRule.objects.exists():
        for rule in load_rules():
            CoverageRule.objects.create(
                cover_type=rule["cover_type"],
                label=rule["label"],
                basis=rule["basis"],
                min_value=Decimal(rule["min_value"]),
                max_value=Decimal(rule["max_value"]),
            )


def _tenant(tenant_id: uuid.UUID | None) -> uuid.UUID:
    from pfm.common.tenancy import current_tenant_id

    return tenant_id or current_tenant_id()


def connect() -> None:
    on_household_created(seed_household)
