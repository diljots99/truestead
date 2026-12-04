"""Optimizer tables (data-model.md). The optimizer stores no loan, balance, rate or tax fact of its
own: only the owner's interim tax input, settings, immutable saved analyses (a record of what was
used) and plans (whose progress is derived on read, never stored)."""

from __future__ import annotations

from typing import Any

from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.db.models import F, Func, IntegerField, Q
from django.db.models.lookups import Exact

from pfm.common.clock import get_clock
from pfm.common.ids import uuid7
from pfm.common.tenancy import TenantOwnedModel


def money(**kw: Any) -> Any:
    return models.DecimalField(max_digits=19, decimal_places=4, **kw)


def _now() -> Any:
    return get_clock().now()


class Owned(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    created_at = models.DateTimeField(default=_now, editable=False)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        abstract = True


class OptimizerTaxInput(Owned):
    class Regime(models.TextChoices):
        OLD = "old"
        NEW = "new"

    person_id = models.UUIDField()
    assessment_year = models.CharField(max_length=7)
    regime = models.CharField(max_length=3, choices=Regime.choices)
    marginal_rate = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    remaining_80c = money(null=True, blank=True)
    note = models.CharField(max_length=500, blank=True, default="")

    class Meta:
        db_table = "optimizer_tax_input"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "person_id", "assessment_year"], name="optimizer_tax_input_key"
            ),
            models.CheckConstraint(
                condition=Q(marginal_rate__isnull=True)
                | Q(marginal_rate__gte=0, marginal_rate__lte=1),
                name="optimizer_tax_rate_range",
            ),
            models.CheckConstraint(
                condition=Q(regime__in=["old", "new"]), name="optimizer_tax_regime"
            ),
        ]


def default_ranking() -> list[str]:
    return ["interest_saved", "debt_free_date", "emi_freed", "loans_closed", "liquidity_kept"]


class OptimizerSettings(Owned):
    objective_ranking = ArrayField(models.TextField(), default=default_ranking)
    objective_weights = models.JSONField(null=True, blank=True)
    default_source_account_ids = ArrayField(models.UUIDField(), null=True, blank=True)
    default_alternative_return = models.DecimalField(
        max_digits=9, decimal_places=6, null=True, blank=True
    )
    rollover_assumed = models.BooleanField(default=True)

    class Meta:
        db_table = "optimizer_settings"
        constraints = [
            models.UniqueConstraint(fields=["tenant_id"], name="optimizer_settings_one_per_tenant"),
            models.CheckConstraint(
                condition=Exact(
                    Func(
                        F("objective_ranking"), function="cardinality", output_field=IntegerField()
                    ),
                    5,
                ),
                name="optimizer_ranking_five",
            ),
        ]


class OptimizerAnalysis(Owned):
    """Append-only: the snapshot, request and result as decimal-string documents."""

    title = models.CharField(max_length=120)
    mode = models.CharField(max_length=13)
    as_of = models.DateField()
    engine_version = models.CharField(max_length=20)
    inputs_hash = models.CharField(max_length=64)
    snapshot = models.JSONField()
    request = models.JSONField()
    result = models.JSONField()
    flags = ArrayField(models.TextField(), default=list)

    class Meta:
        db_table = "optimizer_analysis"
        indexes = [
            models.Index(fields=["tenant_id", "-created_at"], name="optimizer_analysis_list"),
            models.Index(fields=["tenant_id", "inputs_hash"], name="optimizer_analysis_hash"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(mode__in=["lump_sum", "monthly_extra"]), name="optimizer_analysis_mode"
            ),
            models.CheckConstraint(
                condition=Q(inputs_hash__regex=r"^[0-9a-f]{64}$"),
                name="optimizer_analysis_hash_hex",
            ),
        ]


class OptimizerAnalysisState(TenantOwnedModel):
    analysis_id = models.UUIDField(primary_key=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    deleted_by = models.CharField(max_length=64, null=True, blank=True)

    class Meta:
        db_table = "optimizer_analysis_state"


class PrepaymentPlan(Owned):
    class Status(models.TextChoices):
        ACTIVE = "active"
        COMPLETED = "completed"
        ABANDONED = "abandoned"

    name = models.CharField(max_length=120)
    analysis = models.ForeignKey(OptimizerAnalysis, on_delete=models.PROTECT, related_name="plans")
    status = models.CharField(max_length=9, choices=Status.choices, default=Status.ACTIVE)
    mode = models.CharField(max_length=13)
    objective_ranking = ArrayField(models.TextField(), default=list)
    monthly_extra = money(null=True, blank=True)
    remind = models.BooleanField(default=False)
    note = models.CharField(max_length=1000, blank=True, default="")
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "prepayment_plan"
        indexes = [models.Index(fields=["tenant_id", "status"], name="prepayment_plan_status")]
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["active", "completed", "abandoned"]),
                name="prepayment_plan_status_ok",
            ),
            models.CheckConstraint(
                condition=Q(mode__in=["lump_sum", "monthly_extra"]), name="prepayment_plan_mode"
            ),
        ]


class PrepaymentPlanItem(Owned):
    plan = models.ForeignKey(PrepaymentPlan, on_delete=models.CASCADE, related_name="items")
    sequence = models.IntegerField()
    loan_id = models.UUIDField()
    loan_kind = models.CharField(max_length=14)
    planned_amount = money()
    option = models.CharField(max_length=14)
    planned_month = models.DateField(null=True, blank=True)
    reminder_id = models.CharField(max_length=64, null=True, blank=True)

    class Meta:
        db_table = "prepayment_plan_item"
        constraints = [
            models.UniqueConstraint(fields=["plan", "sequence"], name="prepayment_item_sequence"),
            models.CheckConstraint(
                condition=Q(planned_amount__gt=0), name="prepayment_item_amount"
            ),
            models.CheckConstraint(
                condition=Q(loan_kind__in=["loan", "card_emi", "card_revolving"]),
                name="prepayment_item_kind",
            ),
            models.CheckConstraint(
                condition=Q(option__in=["reduce_tenure", "reduce_emi", "not_applicable"]),
                name="prepayment_item_option",
            ),
        ]
