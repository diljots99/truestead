"""Shared pieces of the insurance tables."""

from __future__ import annotations

from typing import Any

from django.db import models

from pfm.common.ids import uuid7
from pfm.common.tenancy import TenantOwnedModel

MONEY: dict[str, Any] = {"max_digits": 19, "decimal_places": 4}
PERCENT: dict[str, Any] = {"max_digits": 9, "decimal_places": 6}


class InsuranceModel(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        abstract = True
        base_manager_name = "unscoped"


def choices(*values: str) -> list[tuple[str, str]]:
    return [(v, v) for v in values]
