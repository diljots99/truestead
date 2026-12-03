"""Net-worth tables. None holds an amount: the dashboard stores no figure (FR-024, R1)."""

from __future__ import annotations

from django.db import models
from django.db.models import Q

from pfm.common.ids import uuid7
from pfm.common.tenancy import TenantOwnedModel


class DashboardShare(TenantOwnedModel):
    """The owner's grant of household headline totals to one member. Append-only: a withdrawal is
    a new event row, and the latest event for a pair is its state."""

    class Event(models.TextChoices):
        GRANTED = "granted"
        WITHDRAWN = "withdrawn"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    grantor_person_id = models.UUIDField()
    grantee_person_id = models.UUIDField()
    event = models.CharField(max_length=10, choices=Event.choices)
    event_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64)

    class Meta:
        db_table = "nw_dashboard_share"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(
                condition=Q(event__in=["granted", "withdrawn"]), name="nw_share_event"
            ),
            models.CheckConstraint(
                condition=~Q(grantor_person_id=models.F("grantee_person_id")),
                name="nw_share_not_self",
            ),
        ]
        indexes = [
            models.Index(
                fields=["tenant_id", "grantee_person_id", "-event_at"], name="nw_share_grantee"
            )
        ]


class DashboardViewMark(TenantOwnedModel):
    """When a user last viewed a date or the history view. A bookmark, not a fact."""

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    user_id = models.BigIntegerField()
    view_key = models.CharField(max_length=200)
    viewed_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "nw_dashboard_view_mark"
        base_manager_name = "unscoped"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "user_id", "view_key"], name="nw_view_mark_once"
            )
        ]


class DashboardSettings(TenantOwnedModel):
    """Per-household setting: how many days without a statement makes an account stale (R7)."""

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    stale_after_days = models.PositiveSmallIntegerField(default=35)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "nw_dashboard_settings"
        base_manager_name = "unscoped"
        constraints = [
            models.UniqueConstraint(fields=["tenant_id"], name="nw_settings_one"),
            models.CheckConstraint(
                condition=Q(stale_after_days__gte=1, stale_after_days__lte=365),
                name="nw_settings_days",
            ),
        ]
