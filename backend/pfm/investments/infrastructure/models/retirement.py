from __future__ import annotations

from django.db import models

from pfm.common.ids import uuid7
from pfm.common.tenancy import TenantOwnedModel
from pfm.investments.infrastructure.models.holdings import Holding


class RetirementAccount(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    holding = models.OneToOneField(Holding, on_delete=models.PROTECT, related_name="retirement")
    scheme = models.CharField(max_length=4, choices=[(s, s) for s in ("epf", "ppf", "nps")])
    opened_on = models.DateField(null=True, blank=True)
    maturity_or_vesting_date = models.DateField(null=True, blank=True)
    establishment_name = models.TextField(null=True, blank=True)
    nps_retirement_age = models.SmallIntegerField(null=True, blank=True)
    last_statement_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "invest_retirement_account"
