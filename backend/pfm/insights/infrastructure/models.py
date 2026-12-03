"""Insights tables: recurring proposals, unusual-spending alerts and their settings."""

from __future__ import annotations

from django.db import models
from django.db.models import Q

from pfm.common.ids import uuid7
from pfm.common.tenancy import TenantOwnedModel


def default_detectors() -> list[str]:
    return ["new_payee", "duplicate", "category_spike", "fee_spike"]


class Stamped(TenantOwnedModel):
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        abstract = True
        base_manager_name = "unscoped"


class RecurringProposal(Stamped):
    class State(models.TextChoices):
        PROPOSED = "proposed"
        ACCEPTED = "accepted"
        DISMISSED = "dismissed"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    payee_id = models.UUIDField()
    name = models.CharField(max_length=200)
    frequency = models.CharField(max_length=10)  # weekly | monthly | quarterly | yearly
    amount_class = models.CharField(max_length=8)  # fixed | variable
    amount = models.DecimalField(max_digits=19, decimal_places=4)
    category_id = models.UUIDField(null=True, blank=True)
    account_id = models.UUIDField(null=True, blank=True)
    next_expected = models.DateField()
    evidence = models.JSONField(default=list)  # entry ids, dates, amounts
    signature = models.CharField(max_length=64)
    state = models.CharField(max_length=10, choices=State.choices, default=State.PROPOSED)
    recurring_item_id = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "ins_recurring_proposal"
        constraints = [
            models.CheckConstraint(
                condition=Q(frequency__in=["weekly", "monthly", "quarterly", "yearly"]),
                name="ins_rp_frequency",
            ),
            models.CheckConstraint(
                condition=Q(amount_class__in=["fixed", "variable"]), name="ins_rp_class"
            ),
            models.UniqueConstraint(
                fields=["tenant_id", "payee_id", "frequency"],
                condition=Q(state="proposed"),
                name="ins_rp_one_open",
            ),
        ]


class SpendingAlert(Stamped):
    class State(models.TextChoices):
        OPEN = "open"
        DISMISSED = "dismissed"
        EXPECTED = "expected"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    type = models.CharField(max_length=14)  # new_payee | duplicate | category_spike | fee_spike
    state = models.CharField(max_length=10, choices=State.choices, default=State.OPEN)
    pattern_key = models.CharField(max_length=200)
    message = models.TextField()
    explanation = models.JSONField(default=dict)
    amount = models.DecimalField(max_digits=19, decimal_places=4, null=True, blank=True)

    class Meta:
        db_table = "ins_spending_alert"
        constraints = [
            models.CheckConstraint(
                condition=Q(type__in=["new_payee", "duplicate", "category_spike", "fee_spike"]),
                name="ins_sa_type",
            ),
            models.UniqueConstraint(fields=["tenant_id", "pattern_key"], name="ins_sa_once"),
        ]


class SpendingAlertEntry(Stamped):
    alert = models.ForeignKey(SpendingAlert, on_delete=models.CASCADE, related_name="entries")
    entry_id = models.UUIDField()

    class Meta:
        db_table = "ins_spending_alert_entry"


class AlertSuppression(Stamped):
    type = models.CharField(max_length=14)
    pattern_key = models.CharField(max_length=200)
    amount_min = models.DecimalField(max_digits=19, decimal_places=4, null=True, blank=True)

    class Meta:
        db_table = "ins_alert_suppression"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "type", "pattern_key"], name="ins_sup_once"
            )
        ]


class InsightSettings(Stamped):
    new_payee_threshold = models.DecimalField(max_digits=19, decimal_places=4, default=5000)
    duplicate_window_hours = models.IntegerField(default=24)
    category_band_percent = models.IntegerField(default=50)
    category_band_floor = models.DecimalField(max_digits=19, decimal_places=4, default=2000)
    fee_band_percent = models.IntegerField(default=100)
    min_history_months = models.IntegerField(default=3)
    detectors_enabled = models.JSONField(default=default_detectors)

    class Meta:
        db_table = "ins_settings"
        constraints = [models.UniqueConstraint(fields=["tenant_id"], name="ins_settings_one")]
