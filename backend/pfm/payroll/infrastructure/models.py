"""Payroll tables. A payslip is a fact copied from a salary slip and never edited.

The slip's identity details (PAN, UAN, bank account, name) are not stored. The salary credit that
the net pay matches lives in the ledger; here it is a plain UUID, so no foreign model is imported.
"""

from __future__ import annotations

from typing import Any

from django.db import models

from pfm.common.ids import uuid7
from pfm.common.tenancy import TenantOwnedModel

MONEY: dict[str, Any] = {"max_digits": 19, "decimal_places": 4}


class Payslip(TenantOwnedModel):
    class Match(models.TextChoices):
        MATCHED = "matched"
        UNMATCHED = "unmatched"
        AMBIGUOUS = "ambiguous"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    employer = models.CharField(max_length=200)
    period = models.DateField(help_text="First day of the month the slip is for.")
    gross = models.DecimalField(**MONEY)
    total_deductions = models.DecimalField(**MONEY)
    net = models.DecimalField(**MONEY)
    earnings = models.JSONField(default=dict)  # label -> amount text
    deductions = models.JSONField(default=dict)  # label -> amount text
    content_key = models.CharField(max_length=64)  # the same slip read twice is one payslip
    document_id = models.UUIDField(null=True, blank=True)
    import_id = models.UUIDField(null=True, blank=True)
    match_state = models.CharField(max_length=10, choices=Match.choices, default=Match.UNMATCHED)
    matched_entry_id = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "payroll_payslip"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "content_key"], name="payroll_payslip_content_unique"
            ),
            models.CheckConstraint(
                condition=models.Q(match_state__in=["matched", "unmatched", "ambiguous"]),
                name="payroll_payslip_match_state",
            ),
        ]
        indexes = [models.Index(fields=["tenant_id", "period"], name="payroll_payslip_period")]
