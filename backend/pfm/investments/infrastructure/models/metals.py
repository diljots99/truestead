from __future__ import annotations

from django.db import models
from django.db.models import Q

from pfm.common.ids import uuid7
from pfm.common.tenancy import TenantOwnedModel
from pfm.investments.infrastructure.models.fields import money
from pfm.investments.infrastructure.models.holdings import Holding


class MetalItem(TenantOwnedModel):
    PURITIES = ["24K", "22K", "18K", "14K", "999", "925", "other", "unknown"]

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    holding = models.OneToOneField(Holding, on_delete=models.PROTECT, related_name="metal_item")
    metal = models.CharField(max_length=8, choices=[("gold", "gold"), ("silver", "silver")])
    description = models.TextField()
    weight_grams = models.DecimalField(max_digits=18, decimal_places=6)
    purity = models.CharField(max_length=8, choices=[(p, p) for p in PURITIES])
    purity_per_mille = models.SmallIntegerField(null=True, blank=True)
    purchase_date = models.DateField(null=True, blank=True)
    cost = money(null=True, blank=True)
    making_charges = money(null=True, blank=True)
    invoice_document_id = models.UUIDField(null=True, blank=True)
    location_note = models.TextField(null=True, blank=True)
    sold_at = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "invest_metal_item"
        constraints = [
            models.CheckConstraint(condition=Q(weight_grams__gt=0), name="invest_metal_weight")
        ]


class PledgeLink(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    metal_item = models.ForeignKey(MetalItem, on_delete=models.PROTECT, related_name="pledges")
    loan_id = models.UUIDField()
    from_date = models.DateField()
    to_date = models.DateField(null=True, blank=True)
    closes_pledge = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="closed_by"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "invest_pledge_link"
