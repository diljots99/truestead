"""Reporting tables (data-model.md). No balance and no ledger fact is stored here: only frozen report
output with its hash, access metadata, and (through the vault) the exported files."""

from __future__ import annotations

from django.db import models
from django.db.models import Q

from pfm.common.ids import uuid7
from pfm.common.tenancy import TenantOwnedModel


class GeneratedReport(TenantOwnedModel):
    """A frozen result. Immutable apart from `saved`, `name`, `superseded_by` and `removed_at`."""

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    name = models.TextField(null=True, blank=True)
    params = models.JSONField()
    generated_at = models.DateTimeField()
    generated_by = models.CharField(max_length=64)
    data_state = models.CharField(max_length=12)
    to_date = models.BooleanField(default=False)
    incomplete = models.BooleanField(default=False)
    valuation_dates = models.JSONField(default=dict)
    checks = models.JSONField(default=list)
    result = models.JSONField()
    result_hash = models.CharField(max_length=64)
    source_index = models.BinaryField(null=True, blank=True)
    saved = models.BooleanField(default=False)
    superseded_by = models.UUIDField(null=True, blank=True)
    removed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "report_generated"
        constraints = [
            models.CheckConstraint(
                condition=Q(data_state__in=["final", "provisional"]), name="report_data_state"
            )
        ]
        indexes = [
            models.Index(fields=["tenant_id", "saved", "-generated_at"], name="report_saved_idx"),
            models.Index(fields=["tenant_id", "result_hash"], name="report_hash_idx"),
        ]


class ReportExport(TenantOwnedModel):
    class Status(models.TextChoices):
        QUEUED = "queued"
        RUNNING = "running"
        SUCCEEDED = "succeeded"
        FAILED = "failed"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    report = models.ForeignKey(GeneratedReport, on_delete=models.PROTECT, related_name="exports")
    format = models.CharField(max_length=4)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.QUEUED)
    document_id = models.UUIDField(null=True, blank=True)
    content_hash = models.CharField(max_length=64, null=True, blank=True)
    failure_reason = models.TextField(null=True, blank=True)
    requested_by = models.CharField(max_length=64)
    requested_at = models.DateTimeField()
    reauthenticated_at = models.DateTimeField()
    idempotency_key = models.CharField(max_length=128)

    class Meta:
        db_table = "report_export"
        constraints = [
            models.CheckConstraint(
                condition=Q(format__in=["xlsx", "pdf"]), name="report_export_format"
            ),
            models.UniqueConstraint(
                fields=["tenant_id", "idempotency_key"], name="report_export_idempotency"
            ),
        ]
        indexes = [models.Index(fields=["tenant_id", "report"], name="report_export_report_idx")]


class GuestGrant(TenantOwnedModel):
    class Status(models.TextChoices):
        INVITED = "invited"
        ACTIVE = "active"
        REVOKED = "revoked"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    guest_user_id = models.IntegerField(null=True, blank=True)
    invited_email = models.TextField()  # sealed with the field key (pfm.common.fieldcrypt-style)
    invited_email_index = models.CharField(max_length=64)
    invitation_hash = models.CharField(max_length=64, null=True, blank=True, unique=True)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.INVITED)
    expires_at = models.DateTimeField()
    periods = models.JSONField(default=list)
    pack_kinds = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)
    granted_by = models.CharField(max_length=64)
    revoked_by = models.CharField(max_length=64, null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "report_guest_grant"
        indexes = [
            models.Index(fields=["tenant_id", "guest_user_id"], name="report_grant_user_idx")
        ]


class GuestGrantExport(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    grant = models.ForeignKey(GuestGrant, on_delete=models.CASCADE, related_name="exports")
    export = models.ForeignKey(ReportExport, on_delete=models.PROTECT, related_name="grants")

    class Meta:
        db_table = "report_guest_grant_export"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "grant", "export"], name="report_grant_export"
            )
        ]


class GuestAccessEvent(TenantOwnedModel):
    """Append-only."""

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    grant = models.ForeignKey(GuestGrant, on_delete=models.PROTECT, related_name="events")
    at = models.DateTimeField()
    action = models.CharField(max_length=16)
    export_id = models.UUIDField(null=True, blank=True)
    ip_hash = models.CharField(max_length=64, blank=True)
    user_agent = models.CharField(max_length=200, blank=True)
    outcome = models.CharField(max_length=16)

    class Meta:
        db_table = "report_guest_access_event"


class ShareLink(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    export = models.ForeignKey(ReportExport, on_delete=models.PROTECT, related_name="links")
    token_hash = models.CharField(max_length=64, unique=True)
    password_hash = models.TextField()
    expires_at = models.DateTimeField()
    max_downloads = models.IntegerField(null=True, blank=True)
    download_count = models.IntegerField(default=0)
    failed_attempts = models.IntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.CharField(max_length=64, null=True, blank=True)
    removed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64)

    class Meta:
        db_table = "report_share_link"
        constraints = [
            models.CheckConstraint(
                condition=Q(max_downloads__isnull=True) | Q(max_downloads__gte=1),
                name="report_link_max_downloads",
            )
        ]


class ShareLinkAccessEvent(TenantOwnedModel):
    """Append-only."""

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    link = models.ForeignKey(ShareLink, on_delete=models.PROTECT, related_name="events")
    at = models.DateTimeField()
    outcome = models.CharField(max_length=16)
    ip_hash = models.CharField(max_length=64, blank=True)
    user_agent = models.CharField(max_length=200, blank=True)

    class Meta:
        db_table = "report_share_link_access_event"


class DownloadTicket(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    link = models.ForeignKey(ShareLink, on_delete=models.PROTECT, related_name="tickets")
    ticket_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "report_download_ticket"


class PublicAccessLog(models.Model):
    """Not tenant-owned: events for tokens that match no link. Append-only; no owner access."""

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    at = models.DateTimeField()
    endpoint = models.CharField(max_length=40)
    token_prefix_hash = models.CharField(max_length=6)
    ip_hash = models.CharField(max_length=64)
    user_agent = models.CharField(max_length=200, blank=True)
    outcome = models.CharField(max_length=20)

    class Meta:
        db_table = "report_public_access_log"
        indexes = [models.Index(fields=["ip_hash", "at"], name="report_public_ip_idx")]
