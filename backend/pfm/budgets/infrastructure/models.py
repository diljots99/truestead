"""Budget tables (data-model.md). Categories and people are plain UUID references."""

from __future__ import annotations

from django.db import models
from django.db.models import Q

from pfm.common.ids import uuid7
from pfm.common.tenancy import TenantOwnedModel


class Stamped(TenantOwnedModel):
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        abstract = True
        base_manager_name = "unscoped"


class Budget(Stamped):
    class Scope(models.TextChoices):
        HOUSEHOLD = "household"
        PERSONAL = "personal"

    class PeriodKind(models.TextChoices):
        MONTH = "month"
        FY = "fy"
        YEAR = "year"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    scope = models.CharField(max_length=10, choices=Scope.choices)
    owner_person_id = models.UUIDField(null=True, blank=True)
    category_id = models.UUIDField()
    kind = models.CharField(max_length=7, default="expense")  # expense | income
    period_kind = models.CharField(max_length=5, choices=PeriodKind.choices)
    period_start = models.DateField()
    amount = models.DecimalField(max_digits=19, decimal_places=4)
    currency = models.CharField(max_length=3, default="INR")
    warn_percent = models.IntegerField(default=80)
    over_percent = models.IntegerField(default=100)
    alerts_enabled = models.BooleanField(default=True)
    shared_with_members = models.BooleanField(default=False)

    class Meta:
        db_table = "budget"
        constraints = [
            models.CheckConstraint(condition=Q(amount__gte=0), name="budget_amount_nonneg"),
            models.CheckConstraint(
                condition=Q(warn_percent__gte=1, warn_percent__lte=100)
                & Q(over_percent__gte=50, over_percent__lte=200),
                name="budget_thresholds",
            ),
            models.CheckConstraint(
                condition=Q(scope="household", owner_person_id__isnull=True)
                | Q(scope="personal", owner_person_id__isnull=False),
                name="budget_scope_owner",
            ),
            models.UniqueConstraint(
                fields=[
                    "tenant_id",
                    "scope",
                    "owner_person_id",
                    "category_id",
                    "period_kind",
                    "period_start",
                ],
                name="budget_one_per_key",
                nulls_distinct=False,
            ),
        ]
        indexes = [
            models.Index(fields=["tenant_id", "period_kind", "period_start"], name="budget_period")
        ]


class RolloverRule(Stamped):
    """Append-only: the latest row effective at or before a period decides (FR-025a)."""

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    scope = models.CharField(max_length=10, default="household")
    owner_person_id = models.UUIDField(null=True, blank=True)
    category_id = models.UUIDField(null=True, blank=True)
    mode = models.CharField(max_length=5, default="off")  # on | off
    effective_from_period = models.DateField()

    class Meta:
        db_table = "budget_rollover_rule"


class BudgetAlertState(Stamped):
    budget = models.ForeignKey(Budget, on_delete=models.CASCADE, related_name="alert_states")
    state = models.CharField(max_length=6, default="none")  # none | warned | over

    class Meta:
        db_table = "budget_alert_state"
        constraints = [models.UniqueConstraint(fields=["budget"], name="budget_alert_state_one")]


class BudgetAlert(Stamped):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    budget = models.ForeignKey(Budget, on_delete=models.CASCADE, related_name="alerts")
    threshold = models.CharField(max_length=5)  # warn | over
    actual = models.DecimalField(max_digits=19, decimal_places=4)
    amount = models.DecimalField(max_digits=19, decimal_places=4)
    message = models.TextField()
    seen_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "budget_alert"


class PeriodSummaryAck(Stamped):
    scope = models.CharField(max_length=10, default="household")
    owner_person_id = models.UUIDField(null=True, blank=True)
    period_start = models.DateField()
    acknowledged_by = models.UUIDField()

    class Meta:
        db_table = "budget_period_ack"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "scope", "owner_person_id", "period_start", "acknowledged_by"],
                name="budget_ack_once",
                nulls_distinct=False,
            )
        ]
