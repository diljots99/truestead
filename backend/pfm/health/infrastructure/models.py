"""Health-score tables (data-model.md). Settings versions and snapshots are append-only.

No table holds a live balance: snapshot input rows are point-in-time evidence."""

from __future__ import annotations

from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.db.models import Q

from pfm.common.ids import uuid7
from pfm.common.tenancy import TenantOwnedModel

KEYS = [
    "savings",
    "debt",
    "liquidity",
    "investments",
    "credit_utilisation",
    "insurance_cover",
    "credit_score",
    "goal_progress",
]


class SettingsVersion(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    version_no = models.PositiveIntegerField()
    effective_from = models.DateTimeField()
    origin = models.CharField(max_length=20)
    note = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "health_settings_version"
        base_manager_name = "unscoped"
        constraints = [
            models.UniqueConstraint(fields=["tenant_id", "version_no"], name="health_version_no"),
            models.CheckConstraint(
                condition=Q(origin__in=["defaults", "edited", "reset_to_defaults"]),
                name="health_version_origin",
            ),
        ]


class ComponentSetting(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    version = models.ForeignKey(SettingsVersion, on_delete=models.PROTECT, related_name="weights")
    component_key = models.CharField(max_length=24)
    weight_pct = models.DecimalField(max_digits=7, decimal_places=4)

    class Meta:
        db_table = "health_component_setting"
        base_manager_name = "unscoped"
        constraints = [
            models.UniqueConstraint(fields=["version", "component_key"], name="health_cs_once"),
            models.CheckConstraint(
                condition=Q(weight_pct__gte=0, weight_pct__lte=100), name="health_cs_range"
            ),
            models.CheckConstraint(condition=Q(component_key__in=KEYS), name="health_cs_key"),
        ]


class BandPoint(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    version = models.ForeignKey(SettingsVersion, on_delete=models.PROTECT, related_name="bands")
    component_key = models.CharField(max_length=24)
    position = models.SmallIntegerField()
    threshold = models.DecimalField(max_digits=14, decimal_places=6)
    score = models.DecimalField(max_digits=9, decimal_places=4)

    class Meta:
        db_table = "health_band_point"
        base_manager_name = "unscoped"
        constraints = [
            models.UniqueConstraint(
                fields=["version", "component_key", "position"], name="health_bp_once"
            ),
            models.CheckConstraint(
                condition=Q(score__gte=0, score__lte=100), name="health_bp_range"
            ),
        ]


class Snapshot(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    scope_kind = models.CharField(max_length=10)
    scope_person_id = models.UUIDField(null=True, blank=True)
    basis = models.CharField(max_length=14)
    as_of = models.DateField()
    settings_version = models.ForeignKey(SettingsVersion, on_delete=models.PROTECT)
    status = models.CharField(max_length=10)
    known_weight_pct = models.DecimalField(max_digits=7, decimal_places=4)
    score = models.DecimalField(max_digits=9, decimal_places=4, null=True, blank=True)
    score_display = models.SmallIntegerField(null=True, blank=True)
    facts_hash = models.CharField(max_length=64)
    computed_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "health_snapshot"
        base_manager_name = "unscoped"
        indexes = [
            models.Index(
                fields=["tenant_id", "scope_kind", "scope_person_id", "basis", "as_of"],
                name="health_snap_lookup",
            )
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["complete", "partial", "none"]), name="health_snap_status"
            ),
            models.CheckConstraint(
                condition=Q(scope_kind="household", scope_person_id__isnull=True)
                | Q(scope_kind="member", scope_person_id__isnull=False),
                name="health_snap_scope",
            ),
            models.CheckConstraint(
                condition=(Q(status="none", score__isnull=True))
                | (Q(status__in=["complete", "partial"], score__isnull=False)),
                name="health_snap_score",
            ),
            models.UniqueConstraint(
                fields=["tenant_id", "basis", "as_of", "settings_version"],
                condition=Q(scope_kind="household"),
                name="health_snap_household_once",
            ),
            models.UniqueConstraint(
                fields=["tenant_id", "scope_person_id", "basis", "as_of", "settings_version"],
                condition=Q(scope_kind="member"),
                name="health_snap_member_once",
            ),
        ]


class ComponentResult(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    snapshot = models.ForeignKey(Snapshot, on_delete=models.PROTECT, related_name="results")
    component_key = models.CharField(max_length=24)
    status = models.CharField(max_length=12)
    unknown_reason = models.CharField(max_length=40, null=True, blank=True)
    unknown_message = models.TextField(null=True, blank=True)
    metric = models.DecimalField(max_digits=14, decimal_places=6, null=True, blank=True)
    metric_unit = models.CharField(max_length=10)
    component_score = models.DecimalField(max_digits=9, decimal_places=4, null=True, blank=True)
    weight_pct = models.DecimalField(max_digits=7, decimal_places=4)
    effective_weight_pct = models.DecimalField(
        max_digits=9, decimal_places=6, null=True, blank=True
    )
    contribution = models.DecimalField(max_digits=9, decimal_places=4, null=True, blank=True)
    is_stale = models.BooleanField(default=False)
    stale_accounts = models.JSONField(default=list)
    window_start = models.DateField(null=True, blank=True)
    window_end = models.DateField(null=True, blank=True)
    notes = ArrayField(models.CharField(max_length=60), default=list)

    class Meta:
        db_table = "health_component_result"
        base_manager_name = "unscoped"
        constraints = [
            models.UniqueConstraint(fields=["snapshot", "component_key"], name="health_cr_once"),
            models.CheckConstraint(
                condition=Q(status__in=["known", "unknown", "not_weighted"]),
                name="health_cr_status",
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        status="unknown",
                        component_score__isnull=True,
                        metric__isnull=True,
                        contribution__isnull=True,
                        unknown_reason__isnull=False,
                    )
                    | Q(status="known", component_score__isnull=False)
                    | Q(status="not_weighted")
                ),
                name="health_cr_unknown_not_zero",
            ),
        ]


class ComponentInput(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    result = models.ForeignKey(ComponentResult, on_delete=models.PROTECT, related_name="inputs")
    input_key = models.CharField(max_length=40)
    label = models.CharField(max_length=200)
    value = models.DecimalField(max_digits=19, decimal_places=4, null=True, blank=True)
    value_unit = models.CharField(max_length=10)
    fact_status = models.CharField(max_length=10)
    source_module = models.CharField(max_length=30, blank=True)
    source_ref = models.CharField(max_length=200, null=True, blank=True)
    as_of = models.DateField(null=True, blank=True)
    held_by_other = models.BooleanField(default=False)
    position = models.SmallIntegerField()

    class Meta:
        db_table = "health_component_input"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(
                condition=Q(fact_status__in=["Verified", "Derived", "Inferred", "Unknown"]),
                name="health_ci_fact_status",
            )
        ]


APPEND_ONLY = [
    "health_settings_version",
    "health_component_setting",
    "health_band_point",
    "health_snapshot",
    "health_component_result",
    "health_component_input",
]
