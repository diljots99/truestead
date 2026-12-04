"""Forecast tables (data-model.md). Plans and settings, derived runs, and append-only accuracy
evidence. No ledger fact is stored here (Principle I)."""

from __future__ import annotations

from typing import Any

from django.db import models
from django.db.models import Q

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


class ForecastSetting(Owned):
    spend_history_months = models.IntegerField(default=6)
    outlier_multiple = models.DecimalField(max_digits=9, decimal_places=6, default=3)
    salary_window_days = models.IntegerField(default=3)
    stale_days = models.IntegerField(default=35)
    late_income_sensitivity_days = models.IntegerField(default=7)
    alert_horizon_days = models.IntegerField(default=30)
    realert_shortfall_growth = money(default=1000)
    disposable_income_view = models.CharField(max_length=20, default="monthly_equivalent")

    class Meta:
        db_table = "fc_setting"
        constraints = [
            models.UniqueConstraint(fields=["tenant_id"], name="fc_setting_one_per_tenant"),
            models.CheckConstraint(
                condition=Q(spend_history_months__gte=2, spend_history_months__lte=12),
                name="fc_setting_history",
            ),
            models.CheckConstraint(condition=Q(outlier_multiple__gt=1), name="fc_setting_outlier"),
            models.CheckConstraint(
                condition=Q(salary_window_days__gte=0, salary_window_days__lte=7),
                name="fc_setting_window",
            ),
            models.CheckConstraint(
                condition=Q(stale_days__gte=7, stale_days__lte=120), name="fc_setting_stale"
            ),
            models.CheckConstraint(
                condition=Q(
                    late_income_sensitivity_days__gte=1, late_income_sensitivity_days__lte=30
                ),
                name="fc_setting_late",
            ),
            models.CheckConstraint(
                condition=Q(alert_horizon_days__gte=1, alert_horizon_days__lte=60),
                name="fc_setting_alert",
            ),
            models.CheckConstraint(
                condition=Q(realert_shortfall_growth__gt=0), name="fc_setting_regrow"
            ),
            models.CheckConstraint(
                condition=Q(disposable_income_view__in=["actual_month", "monthly_equivalent"]),
                name="fc_setting_view",
            ),
        ]


class AccountMinimum(Owned):
    account_id = models.UUIDField()
    effective_from = models.DateField()
    minimum = money()

    class Meta:
        db_table = "fc_account_minimum"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "account_id", "effective_from"], name="fc_minimum_version"
            ),
            models.CheckConstraint(condition=Q(minimum__gte=0), name="fc_minimum_non_negative"),
        ]


class IncomeProposal(Owned):
    account_id = models.UUIDField()
    kind = models.CharField(max_length=20)
    proposed_amount = money()
    range_low = money()
    range_high = money()
    day_of_month = models.IntegerField()
    sample_entry_ids = models.JSONField(default=list)
    source_candidate_ref = models.TextField(default="")
    state = models.CharField(max_length=12, default="proposed")
    recurring_item_id = models.UUIDField(null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.CharField(max_length=64, null=True, blank=True)

    class Meta:
        db_table = "fc_income_proposal"
        constraints = [
            models.CheckConstraint(
                condition=Q(state__in=["proposed", "confirmed", "dismissed"]),
                name="fc_proposal_state",
            ),
            models.CheckConstraint(
                condition=Q(kind__in=["salary", "other_recurring"]), name="fc_proposal_kind"
            ),
            models.UniqueConstraint(
                fields=["tenant_id", "source_candidate_ref"], name="fc_proposal_candidate"
            ),
        ]


class IncomeStream(Owned):
    recurring_item_id = models.UUIDField()
    role = models.CharField(max_length=20)
    window_days = models.IntegerField(default=3)
    state = models.CharField(max_length=10, default="active")

    class Meta:
        db_table = "fc_income_stream"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "recurring_item_id"], name="fc_stream_item"
            ),
            models.CheckConstraint(
                condition=Q(state__in=["active", "ended"]), name="fc_stream_state"
            ),
        ]


class Scenario(Owned):
    name = models.TextField()
    note = models.TextField(null=True, blank=True)
    state = models.CharField(max_length=10, default="active")

    class Meta:
        db_table = "fc_scenario"
        constraints = [
            models.CheckConstraint(
                condition=Q(state__in=["active", "archived"]), name="fc_scen_state"
            ),
            models.UniqueConstraint(
                fields=["tenant_id", "name"], condition=Q(state="active"), name="fc_scen_name"
            ),
        ]


class ScenarioOverride(Owned):
    scenario = models.ForeignKey(Scenario, on_delete=models.CASCADE, related_name="overrides")
    kind = models.CharField(max_length=20)
    source_ref = models.TextField()
    from_date = models.DateField()
    to_date = models.DateField(null=True, blank=True)
    new_amount = money(null=True, blank=True)
    shift_days = models.IntegerField(null=True, blank=True)

    class Meta:
        db_table = "fc_scenario_override"
        constraints = [
            models.CheckConstraint(
                condition=Q(
                    kind__in=["pause_source", "change_amount", "shift_date", "change_income"]
                ),
                name="fc_override_kind",
            )
        ]


class PlannedItem(Owned):
    scenario = models.ForeignKey(
        Scenario, null=True, blank=True, on_delete=models.CASCADE, related_name="planned_items"
    )
    name = models.TextField()
    direction = models.CharField(max_length=3)
    account_id = models.UUIDField()
    amount = money()
    low_amount = money(null=True, blank=True)
    high_amount = money(null=True, blank=True)
    currency = models.CharField(max_length=3, default="INR")
    source_kind = models.CharField(max_length=20, default="owner_planned")
    commitment_class = models.CharField(max_length=12, default="other")
    expense_amount = money(default=0)
    recurrence = models.CharField(max_length=10, default="one_off")
    first_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    state = models.CharField(max_length=10, default="active")

    class Meta:
        db_table = "fc_planned_item"
        constraints = [
            models.CheckConstraint(condition=Q(direction__in=["in", "out"]), name="fc_planned_dir"),
            models.CheckConstraint(condition=Q(amount__gt=0), name="fc_planned_amount"),
            models.CheckConstraint(
                condition=Q(source_kind__in=["owner_planned", "owner_rent"]), name="fc_planned_kind"
            ),
            models.CheckConstraint(
                condition=Q(recurrence__in=["one_off", "weekly", "monthly", "quarterly", "yearly"]),
                name="fc_planned_recurrence",
            ),
            models.CheckConstraint(
                condition=Q(state__in=["active", "ended"]), name="fc_planned_state"
            ),
        ]


class OutlierDecision(Owned):
    entry_id = models.UUIDField()
    include = models.BooleanField()
    decided_at = models.DateTimeField(default=_now)
    decided_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "fc_outlier_decision"
        constraints = [
            models.UniqueConstraint(fields=["tenant_id", "entry_id"], name="fc_outlier_entry")
        ]


# ---------------------------------------------------------------- derived data


class ForecastRun(Owned):
    scope = models.CharField(max_length=10, default="base")
    role = models.CharField(max_length=12)
    trigger = models.CharField(max_length=12)
    as_of_date = models.DateField()
    computed_at = models.DateTimeField(default=_now)
    engine_version = models.TextField()
    input_hash = models.CharField(max_length=64)
    snapshot = models.JSONField(null=True, blank=True)
    result_hash = models.CharField(max_length=64, default="")
    assumptions = models.JSONField(default=list)
    headline = models.JSONField(default=dict)
    failure_reason = models.TextField(null=True, blank=True)
    duration_ms = models.IntegerField(default=0)

    class Meta:
        db_table = "fc_run"
        constraints = [
            models.CheckConstraint(
                condition=Q(role__in=["current", "superseded", "checkpoint", "failed"]),
                name="fc_run_role",
            ),
            models.CheckConstraint(
                condition=Q(trigger__in=["event", "nightly", "manual", "checkpoint"]),
                name="fc_run_trigger",
            ),
            models.UniqueConstraint(
                fields=["tenant_id", "scope"],
                condition=Q(role="current"),
                name="fc_run_one_current",
            ),
        ]
        indexes = [
            models.Index(fields=["tenant_id", "role", "-computed_at"], name="fc_run_role_idx")
        ]


class ProjectedItem(Owned):
    run = models.ForeignKey(ForecastRun, on_delete=models.CASCADE, related_name="items")
    item_date = models.DateField()
    account_id = models.UUIDField()
    direction = models.CharField(max_length=3)
    amount = money()
    low_amount = money()
    high_amount = money()
    currency = models.CharField(max_length=3, default="INR")
    exactness = models.CharField(max_length=10)
    status = models.CharField(max_length=10)
    source_kind = models.CharField(max_length=20)
    source_ref = models.TextField()
    label = models.TextField()
    commitment_class = models.CharField(max_length=12)
    expense_amount = money()
    income_amount = money(default=0)

    class Meta:
        db_table = "fc_projected_item"
        constraints = [
            models.CheckConstraint(
                condition=Q(
                    low_amount__lte=models.F("amount"), high_amount__gte=models.F("amount")
                ),
                name="fc_item_range",
            )
        ]
        indexes = [
            models.Index(fields=["run", "item_date"], name="fc_item_date_idx"),
            models.Index(fields=["run", "account_id", "item_date"], name="fc_item_acc_idx"),
        ]


class ProjectedBalance(Owned):
    run = models.ForeignKey(ForecastRun, on_delete=models.CASCADE, related_name="balances")
    series = models.CharField(max_length=24)
    account_id = models.UUIDField(null=True, blank=True)
    day = models.DateField()
    granularity = models.CharField(max_length=10)
    expected = money()
    low = money()
    high = money()
    lowest_in_period = money(null=True, blank=True)

    class Meta:
        db_table = "fc_projected_balance"
        indexes = [models.Index(fields=["run", "series", "account_id", "day"], name="fc_bal_idx")]


class SpendingEstimate(Owned):
    run = models.ForeignKey(ForecastRun, on_delete=models.CASCADE, related_name="estimates")
    category_id = models.TextField()
    funding = models.CharField(max_length=6)
    months_used = models.IntegerField()
    typical_monthly = money()
    low_monthly = money()
    high_monthly = money()
    outlier_entry_ids = models.JSONField(default=list)
    included_outlier_entry_ids = models.JSONField(default=list)

    class Meta:
        db_table = "fc_spending_estimate"
        constraints = [
            models.CheckConstraint(
                condition=Q(funding__in=["liquid", "card"]), name="fc_est_funding"
            )
        ]


class BalanceFlag(Owned):
    account_id = models.UUIDField()
    kind = models.CharField(max_length=14)
    first_breach_date = models.DateField()
    last_breach_date = models.DateField()
    shortfall = money()
    lowest_balance = money()
    threshold = money()
    cause_source_ref = models.TextField(default="")
    cause_label = models.TextField(default="")
    cause_amount = money(default=0)
    surplus_accounts = models.JSONField(default=list)
    suggestion = models.JSONField(null=True, blank=True)
    state = models.CharField(max_length=8, default="open")
    opened_run_id = models.UUIDField()
    last_seen_run_id = models.UUIDField()
    cleared_at = models.DateTimeField(null=True, blank=True)
    alert_ref = models.TextField(null=True, blank=True)
    alerted_shortfall = money(null=True, blank=True)
    alerted_date = models.DateField(null=True, blank=True)

    class Meta:
        db_table = "fc_flag"
        constraints = [
            models.CheckConstraint(
                condition=Q(kind__in=["negative", "below_minimum"]), name="fc_flag_kind"
            ),
            models.CheckConstraint(
                condition=Q(state__in=["open", "cleared"]), name="fc_flag_state"
            ),
            models.UniqueConstraint(
                fields=["tenant_id", "account_id", "kind", "first_breach_date"],
                condition=Q(state="open"),
                name="fc_flag_open_unique",
            ),
        ]


# ---------------------------------------------------------------- measurement evidence


class AccuracyRecord(Owned):
    checkpoint_run_id = models.UUIDField()
    made_on = models.DateField()
    due_on = models.DateField()
    account_ids = models.JSONField(default=list)
    projected_total = money()
    projected_low = money()
    projected_high = money()
    input_hash = models.CharField(max_length=64)

    class Meta:
        db_table = "fc_accuracy_record"
        constraints = [
            models.UniqueConstraint(fields=["tenant_id", "made_on"], name="fc_accuracy_week")
        ]


class AccuracyMeasurement(Owned):
    record = models.OneToOneField(
        AccuracyRecord, on_delete=models.PROTECT, related_name="measurement"
    )
    status = models.CharField(max_length=12)
    reason = models.TextField(null=True, blank=True)
    actual_total = money(null=True, blank=True)
    error = money(null=True, blank=True)
    error_pct = models.DecimalField(null=True, blank=True, max_digits=20, decimal_places=6)
    within_range = models.BooleanField(null=True, blank=True)
    measured_at = models.DateTimeField(default=_now)

    class Meta:
        db_table = "fc_accuracy_measurement"
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["measured", "unmeasurable"]), name="fc_measure_status"
            )
        ]
