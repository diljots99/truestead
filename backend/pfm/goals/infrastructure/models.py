"""Goals tables (data-model.md). No table stores a balance, progress figure or projection.

The stored amounts are the owner's inputs (targets, planned contributions, earmark amounts, rates),
point-in-time evidence (snapshots, outcomes) and a fact copied at link time (spend links).
Append-only tables reject UPDATE and DELETE by trigger (see the migration).
"""

from __future__ import annotations

from django.db import models
from django.db.models import Q

from pfm.common.ids import uuid7
from pfm.common.tenancy import TenantOwnedModel

GOAL_TYPES = [
    "emergency_fund",
    "wedding",
    "vacation",
    "home_down_payment",
    "vehicle",
    "education",
    "custom",
]
ASSET_TYPES = ["equity", "hybrid", "debt", "gold_silver", "retirement", "crypto", "cash_savings"]


class Goal(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    name = models.CharField(max_length=80)
    type = models.CharField(max_length=20)
    scope = models.CharField(max_length=10)
    owner_person_id = models.UUIDField(null=True, blank=True)
    created_by_person_id = models.UUIDField()
    shared = models.BooleanField(default=False)
    target_kind = models.CharField(max_length=20)
    target_amount = models.DecimalField(max_digits=19, decimal_places=4, null=True, blank=True)
    currency = models.CharField(max_length=3, default="INR")
    inflation_rate = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    inflation_base_date = models.DateField(null=True, blank=True)
    target_date = models.DateField(null=True, blank=True)
    priority = models.IntegerField()
    planned_monthly = models.DecimalField(max_digits=19, decimal_places=4, null=True, blank=True)
    status = models.CharField(max_length=10, default="active")
    achieved_on = models.DateField(null=True, blank=True)
    closed_on = models.DateField(null=True, blank=True)
    notes = models.TextField(null=True, blank=True)
    version = models.IntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "goal"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(condition=Q(type__in=GOAL_TYPES), name="goal_type_valid"),
            models.CheckConstraint(
                condition=Q(scope__in=["household", "personal"]), name="goal_scope_valid"
            ),
            models.CheckConstraint(
                condition=Q(status__in=["active", "achieved", "spent", "abandoned"]),
                name="goal_status_valid",
            ),
            models.CheckConstraint(
                condition=Q(scope="personal", owner_person_id__isnull=False)
                | Q(scope="household", owner_person_id__isnull=True),
                name="goal_scope_owner",
            ),
            models.CheckConstraint(
                condition=Q(scope="household") | Q(shared=False), name="goal_personal_unshared"
            ),
            models.CheckConstraint(
                condition=Q(target_kind__in=["fixed", "inflation_adjusted", "emergency_computed"]),
                name="goal_target_kind_valid",
            ),
            models.CheckConstraint(
                condition=Q(target_kind="emergency_computed", type="emergency_fund")
                | (~Q(target_kind="emergency_computed") & ~Q(type="emergency_fund")),
                name="goal_emergency_kind",
            ),
            models.CheckConstraint(
                condition=Q(target_kind="emergency_computed", target_amount__isnull=True)
                | (~Q(target_kind="emergency_computed") & Q(target_amount__gt=0)),
                name="goal_target_amount",
            ),
            models.CheckConstraint(
                condition=Q(type="emergency_fund", target_kind="emergency_computed")
                | Q(target_date__isnull=False),
                name="goal_target_date_required",
            ),
            models.CheckConstraint(
                condition=Q(inflation_rate__isnull=True)
                | (Q(inflation_rate__gte=0) & Q(inflation_rate__lte=1)),
                name="goal_inflation_range",
            ),
            models.CheckConstraint(
                condition=Q(planned_monthly__isnull=True) | Q(planned_monthly__gte=0),
                name="goal_planned_nonneg",
            ),
            models.UniqueConstraint(
                fields=["tenant_id", "scope", "owner_person_id"],
                condition=Q(type="emergency_fund", status="active"),
                name="goal_one_active_emergency_fund",
                nulls_distinct=False,
            ),
        ]


class GoalEmergencyFund(TenantOwnedModel):
    goal = models.OneToOneField(
        Goal, primary_key=True, on_delete=models.PROTECT, related_name="emergency"
    )
    months_multiple = models.SmallIntegerField()
    override_target = models.DecimalField(max_digits=19, decimal_places=4, null=True, blank=True)

    class Meta:
        db_table = "goal_emergency_fund"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(
                condition=Q(months_multiple__gte=1, months_multiple__lte=36),
                name="goal_ef_months",
            ),
            models.CheckConstraint(
                condition=Q(override_target__isnull=True) | Q(override_target__gt=0),
                name="goal_ef_override",
            ),
        ]


class GoalSettings(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    default_emergency_months = models.SmallIntegerField(default=6)
    average_window_months = models.SmallIntegerField(default=6)
    min_history_months = models.SmallIntegerField(default=2)
    horizon_months = models.IntegerField(default=600)
    completion_status_margin_months = models.SmallIntegerField(default=1)

    class Meta:
        db_table = "goal_settings"
        base_manager_name = "unscoped"
        constraints = [
            models.UniqueConstraint(fields=["tenant_id"], name="goal_settings_one_per_tenant")
        ]


class GoalRateAssumption(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    asset_type = models.CharField(max_length=14)
    annual_rate = models.DecimalField(max_digits=9, decimal_places=6)
    effective_from = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "goal_rate_assumption"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(condition=Q(asset_type__in=ASSET_TYPES), name="goal_ra_asset"),
            models.CheckConstraint(
                condition=Q(annual_rate__gte=-0.5, annual_rate__lte=1), name="goal_ra_range"
            ),
        ]


class GoalRateOverride(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    goal = models.ForeignKey(Goal, on_delete=models.PROTECT, related_name="rate_overrides")
    asset_type = models.CharField(max_length=14)
    annual_rate = models.DecimalField(max_digits=9, decimal_places=6)

    class Meta:
        db_table = "goal_rate_override"
        base_manager_name = "unscoped"
        constraints = [
            models.UniqueConstraint(fields=["goal", "asset_type"], name="goal_ro_once"),
            models.CheckConstraint(condition=Q(asset_type__in=ASSET_TYPES), name="goal_ro_asset"),
            models.CheckConstraint(
                condition=Q(annual_rate__gte=-0.5, annual_rate__lte=1), name="goal_ro_range"
            ),
        ]


class GoalSource(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    goal = models.ForeignKey(Goal, on_delete=models.PROTECT, related_name="sources")
    source_kind = models.CharField(max_length=10)
    source_id = models.UUIDField()
    linked_by = models.UUIDField()
    linked_on = models.DateField()
    ended_on = models.DateField(null=True, blank=True)
    end_reason = models.CharField(max_length=20, null=True, blank=True)
    ineligible_since = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "goal_source"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(
                condition=Q(source_kind__in=["account", "holding"]), name="goal_src_kind"
            ),
            models.CheckConstraint(
                condition=Q(end_reason__isnull=True)
                | Q(
                    end_reason__in=[
                        "unlinked",
                        "account_closed",
                        "holding_sold",
                        "goal_spent",
                        "goal_abandoned",
                    ]
                ),
                name="goal_src_reason",
            ),
            models.UniqueConstraint(
                fields=["tenant_id", "source_kind", "source_id"],
                condition=Q(ended_on__isnull=True),
                name="goal_src_one_active_link",
            ),
        ]


class Earmark(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    goal = models.ForeignKey(Goal, on_delete=models.PROTECT, related_name="earmarks")
    account_id = models.UUIDField()
    member_person_id = models.UUIDField()
    currency = models.CharField(max_length=3, default="INR")
    created_on = models.DateField()
    ended_on = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "goal_earmark"
        base_manager_name = "unscoped"
        constraints = [
            models.UniqueConstraint(
                fields=["goal", "account_id", "member_person_id"],
                condition=Q(ended_on__isnull=True),
                name="goal_earmark_one_active",
            )
        ]


class EarmarkChange(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    earmark = models.ForeignKey(Earmark, on_delete=models.PROTECT, related_name="changes")
    effective_on = models.DateField()
    amount_after = models.DecimalField(max_digits=19, decimal_places=4)
    delta = models.DecimalField(max_digits=19, decimal_places=4)
    reason = models.CharField(max_length=10)
    note = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "goal_earmark_change"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(condition=Q(amount_after__gte=0), name="goal_ec_nonneg"),
            models.CheckConstraint(
                condition=Q(reason__in=["set", "increase", "decrease", "released"]),
                name="goal_ec_reason",
            ),
        ]


class EmergencyFundSnapshot(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    goal = models.ForeignKey(Goal, on_delete=models.PROTECT, related_name="snapshots")
    month = models.DateField()
    months_multiple = models.SmallIntegerField()
    essential_average = models.DecimalField(max_digits=19, decimal_places=4)
    essential_basis = models.CharField(max_length=24)
    emi_total = models.DecimalField(max_digits=19, decimal_places=4)
    computed_target = models.DecimalField(max_digits=19, decimal_places=4)
    cause = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "goal_emergency_snapshot"
        base_manager_name = "unscoped"
        constraints = [
            models.UniqueConstraint(fields=["goal", "month"], name="goal_snapshot_once"),
            models.CheckConstraint(
                condition=Q(essential_basis__in=["essential_categories", "all_expense_categories"]),
                name="goal_snapshot_basis",
            ),
        ]


class GoalSpendLink(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    goal = models.ForeignKey(Goal, on_delete=models.PROTECT, related_name="spend_links")
    entry_id = models.UUIDField()
    amount = models.DecimalField(max_digits=19, decimal_places=4)
    spent_on = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "goal_spend_link"
        base_manager_name = "unscoped"
        constraints = [
            models.UniqueConstraint(fields=["tenant_id", "entry_id"], name="goal_spend_entry_once"),
            models.CheckConstraint(condition=Q(amount__gt=0), name="goal_spend_positive"),
        ]


class GoalOutcome(TenantOwnedModel):
    goal = models.OneToOneField(
        Goal, primary_key=True, on_delete=models.PROTECT, related_name="outcome"
    )
    kind = models.CharField(max_length=10)
    target_amount = models.DecimalField(max_digits=19, decimal_places=4, null=True, blank=True)
    saved_amount = models.DecimalField(max_digits=19, decimal_places=4)
    spent_amount = models.DecimalField(max_digits=19, decimal_places=4, null=True, blank=True)
    achieved_on = models.DateField(null=True, blank=True)
    closed_on = models.DateField()
    sources = models.JSONField(default=list)
    archived_at = models.DateTimeField()
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "goal_outcome"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(
                condition=Q(kind__in=["spent", "abandoned"]), name="goal_oc_kind"
            )
        ]


class GoalSourcePrompt(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    goal = models.ForeignKey(Goal, on_delete=models.PROTECT, related_name="prompts")
    ended_source = models.ForeignKey(GoalSource, on_delete=models.PROTECT, related_name="+")
    kind = models.CharField(max_length=15)
    created_on = models.DateField()
    resolved_on = models.DateField(null=True, blank=True)
    resolution = models.CharField(max_length=15, null=True, blank=True)

    class Meta:
        db_table = "goal_source_prompt"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(
                condition=Q(kind__in=["holding_sold", "account_closed"]), name="goal_prompt_kind"
            ),
            models.CheckConstraint(
                condition=Q(resolution__isnull=True)
                | Q(resolution__in=["linked_account", "earmarked", "dismissed"]),
                name="goal_prompt_resolution",
            ),
        ]
