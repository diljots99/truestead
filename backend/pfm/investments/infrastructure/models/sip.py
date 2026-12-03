from __future__ import annotations

from django.db import models
from django.db.models import Q

from pfm.common.ids import uuid7
from pfm.common.tenancy import TenantOwnedModel
from pfm.investments.infrastructure.models.fields import money, quantity
from pfm.investments.infrastructure.models.holdings import Holding


class SipPlan(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    holding = models.ForeignKey(Holding, on_delete=models.PROTECT, related_name="sip_plans")
    amount = money()
    day_of_month = models.SmallIntegerField()
    paying_account_id = models.UUIDField(null=True, blank=True)
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=10, default="detected")
    origin = models.CharField(max_length=10, default="owner")
    obligation_id = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "invest_sip_plan"
        constraints = [
            models.CheckConstraint(
                condition=Q(day_of_month__gte=1, day_of_month__lte=31), name="invest_sip_day"
            ),
            models.CheckConstraint(
                condition=Q(status__in=["detected", "active", "paused", "ended"]),
                name="invest_sip_status",
            ),
            models.CheckConstraint(condition=Q(amount__gt=0), name="invest_sip_amount"),
        ]


class HoldingDiscrepancy(TenantOwnedModel):
    STATUSES = ["open", "resolved_by_transaction", "statement_wrong", "dismissed_with_reason"]

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    holding = models.ForeignKey(Holding, on_delete=models.PROTECT, related_name="discrepancies")
    source_document_id = models.UUIDField(null=True, blank=True)
    as_of = models.DateField()
    statement_quantity = quantity()
    platform_quantity = quantity()
    status = models.CharField(max_length=24, default="open")
    resolution_note = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "invest_discrepancy"
        constraints = [
            models.CheckConstraint(
                condition=Q(status="open")
                | Q(status="resolved_by_transaction")
                | (Q(resolution_note__isnull=False) & ~Q(resolution_note="")),
                name="invest_discrepancy_note",
            )
        ]
