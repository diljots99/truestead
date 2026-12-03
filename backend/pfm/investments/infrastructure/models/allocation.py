from __future__ import annotations

from django.db import models

from pfm.common.ids import uuid7
from pfm.common.tenancy import TenantOwnedModel
from pfm.investments.infrastructure.models.fields import pct
from pfm.investments.infrastructure.models.holdings import Holding


class TargetAllocation(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    effective_from = models.DateField()
    asset_class = models.CharField(max_length=16)
    percent = pct()
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "invest_target_allocation"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "effective_from", "asset_class"], name="invest_target_key"
            )
        ]


class AllocationSplit(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    holding = models.ForeignKey(Holding, on_delete=models.PROTECT, related_name="splits")
    effective_from = models.DateField()
    asset_class = models.CharField(max_length=16)
    percent = pct()
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "invest_allocation_split"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "holding", "effective_from", "asset_class"],
                name="invest_split_key",
            )
        ]


class InvestmentSettings(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    stale_working_days = models.SmallIntegerField(default=5)
    unmatched_leg_days = models.SmallIntegerField(default=7)
    price_move_quarantine_pct = models.DecimalField(max_digits=9, decimal_places=4, default=40)
    default_view = models.CharField(max_length=16, default="responsibility")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "invest_settings"
