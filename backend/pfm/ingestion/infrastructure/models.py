"""Staging tables for statement and email ingestion (data-model.md).

This module stores no financial fact: staged lines are evidence being read. References into other
modules are plain UUID columns with database foreign keys added in the migration.
"""

from __future__ import annotations

from typing import Any

from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.db.models import Q

from pfm.common.ids import uuid7
from pfm.common.tenancy import TenantOwnedModel


def money(*, null: bool = False) -> models.DecimalField[Any, Any]:
    """A NUMERIC(19,4) amount, exactly as in data-model.md."""
    return models.DecimalField(max_digits=19, decimal_places=4, null=null, blank=null)


class Stamped(TenantOwnedModel):
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        abstract = True
        base_manager_name = "unscoped"


class Import(Stamped):
    class State(models.TextChoices):
        RECEIVED = "received"
        READING = "reading"
        NEEDS_REVIEW = "needs_review"
        READY = "ready"
        POSTING = "posting"
        POSTED = "posted"
        DUPLICATE = "duplicate"
        FAILED = "failed"
        UNDONE = "undone"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    document_id = models.UUIDField()
    kind = models.CharField(max_length=10, default="statement")  # statement | alert | <module kind>
    source = models.CharField(max_length=10, default="upload")  # upload | email
    source_ref = models.JSONField(null=True, blank=True)
    state = models.CharField(max_length=14, choices=State.choices, default="received")
    stage = models.CharField(max_length=40, default="received")
    progress = models.IntegerField(default=0)
    attempt = models.IntegerField(default=1)
    account_id = models.UUIDField(null=True, blank=True)
    reader_key = models.TextField(null=True, blank=True)
    reader_version = models.IntegerField(null=True, blank=True)
    reader_kind = models.CharField(max_length=10, null=True, blank=True)
    read_by = models.CharField(max_length=10, default="reader")  # reader | ai
    statement_id = models.UUIDField(null=True, blank=True)
    supersedes_import = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="superseded_by"
    )
    issuer_hint = models.TextField(null=True, blank=True)
    auto_posted = models.BooleanField(default=False)
    error = models.TextField(null=True, blank=True)
    posted_at = models.DateTimeField(null=True, blank=True)
    posted_by = models.CharField(max_length=64, null=True, blank=True)
    undone_at = models.DateTimeField(null=True, blank=True)
    undone_by = models.CharField(max_length=64, null=True, blank=True)

    class Meta:
        db_table = "ingest_import"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "document_id"], name="import_document_unique"
            ),
            models.CheckConstraint(
                condition=~Q(read_by="ai") | Q(auto_posted=False), name="import_ai_never_auto"
            ),
            models.CheckConstraint(
                condition=~Q(state__in=["posting", "posted"])
                | Q(account_id__isnull=False)
                | ~Q(kind="statement"),
                name="import_account_before_posting",
            ),
            models.CheckConstraint(
                condition=Q(statement_id__isnull=True) | Q(state__in=["posted", "undone"]),
                name="import_statement_only_when_posted",
            ),
        ]
        indexes = [
            models.Index(
                fields=["tenant_id", "state", "-posted_at"], name="import_state_posted_idx"
            ),
            models.Index(fields=["tenant_id", "account_id"], name="import_account_idx"),
        ]


class ExtractedStatement(Stamped):
    import_obj = models.OneToOneField(
        Import,
        primary_key=True,
        on_delete=models.PROTECT,
        related_name="statement_data",
        db_column="import_id",
    )
    institution_code = models.TextField(null=True, blank=True)
    statement_type = models.CharField(max_length=12, default="bank_account")
    period_start = models.DateField(null=True, blank=True)
    period_end = models.DateField(null=True, blank=True)
    opening_balance = money(null=True)
    closing_balance = money(null=True)
    previous_balance = money(null=True)
    total_amount_due = money(null=True)
    currency = models.CharField(max_length=3, default="INR")
    account_last4 = models.CharField(max_length=4, null=True, blank=True)
    account_number_index = models.BinaryField(null=True, blank=True)
    holder_name = models.TextField(null=True, blank=True)
    balances_declared_by_owner = models.BooleanField(default=False)
    ocr_used = models.BooleanField(default=False)
    min_confidence = models.DecimalField(null=True, blank=True, max_digits=5, decimal_places=2)
    content_signature = models.CharField(max_length=64, default="")
    trimmed_start = models.DateField(null=True, blank=True)
    trimmed_end = models.DateField(null=True, blank=True)
    trimmed_opening = money(null=True)
    gate_status = models.CharField(max_length=8, default="not_run")
    gate_check = models.CharField(max_length=12, null=True, blank=True)
    gate_break_ordinal = models.IntegerField(null=True, blank=True)
    gate_expected = money(null=True)
    gate_found = money(null=True)
    gate_note = models.TextField(null=True, blank=True)
    opening_gap = money(null=True)
    extraction_version = models.IntegerField(default=1)

    class Meta:
        db_table = "ingest_extracted_statement"
        constraints = [
            models.CheckConstraint(
                condition=Q(gate_status__in=["not_run", "pass", "fail"]), name="stmt_gate_status"
            ),
            models.CheckConstraint(
                condition=Q(statement_type__in=["bank_account", "credit_card"]),
                name="stmt_type_valid",
            ),
        ]
        indexes = [models.Index(fields=["tenant_id", "period_end"], name="stmt_period_end_idx")]


class ExtractedLine(Stamped):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    import_obj = models.ForeignKey(
        Import, on_delete=models.PROTECT, related_name="lines", db_column="import_id"
    )
    extraction_version = models.IntegerField(default=1)
    ordinal = models.IntegerField()
    line_date = models.DateField(null=True, blank=True)
    narration = models.TextField()
    description = models.TextField()
    amount = money()
    direction = models.CharField(max_length=6)
    running_balance = money(null=True)
    reference = models.TextField(null=True, blank=True)
    page = models.IntegerField(null=True, blank=True)
    bbox = models.JSONField(null=True, blank=True)
    sheet_row = models.IntegerField(null=True, blank=True)
    upi_status = models.CharField(max_length=10, default="not_upi")
    upi = models.JSONField(null=True, blank=True)
    line_signature = models.CharField(max_length=64, default="")
    dup_status = models.CharField(max_length=16, default="new")
    entry_id = models.UUIDField(null=True, blank=True)
    alert_state = models.CharField(max_length=12, null=True, blank=True)
    confirmed_by_line = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="confirms"
    )
    corrected = models.BooleanField(default=False)

    class Meta:
        db_table = "ingest_extracted_line"
        constraints = [
            models.UniqueConstraint(
                fields=["import_obj", "extraction_version", "ordinal"], name="line_ordinal_unique"
            ),
            models.UniqueConstraint(
                fields=["entry_id"],
                condition=Q(entry_id__isnull=False)
                & ~Q(dup_status__in=["matched_manual", "matched_alert"]),
                name="line_one_posted_entry",
            ),
            models.UniqueConstraint(
                fields=["entry_id"],
                condition=Q(dup_status__in=["matched_manual", "matched_alert"]),
                name="line_one_claim_per_entry",
            ),
            models.CheckConstraint(condition=Q(amount__gte=0), name="line_amount_positive"),
            models.CheckConstraint(
                condition=Q(direction__in=["debit", "credit"]), name="line_direction_valid"
            ),
        ]
        indexes = [
            models.Index(fields=["import_obj", "extraction_version"], name="line_import_idx")
        ]


class ExtractionCorrection(Stamped):
    """Append-only: who changed what and why (FR-013)."""

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    import_obj = models.ForeignKey(
        Import, on_delete=models.PROTECT, related_name="corrections", db_column="import_id"
    )
    line_id = models.UUIDField(null=True, blank=True)
    field = models.TextField()
    before = models.TextField()
    after = models.TextField()
    reason = models.TextField()

    class Meta:
        db_table = "ingest_extraction_correction"


class LineMatch(Stamped):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    import_obj = models.ForeignKey(
        Import, on_delete=models.PROTECT, related_name="matches", db_column="import_id"
    )
    line = models.ForeignKey(ExtractedLine, on_delete=models.PROTECT, related_name="matches")
    entry_id = models.UUIDField()
    kind = models.CharField(max_length=6)  # manual | alert
    score = models.IntegerField()
    reasons = ArrayField(models.TextField(), default=list)
    state = models.CharField(max_length=14, default="proposed")
    decided_by = models.CharField(max_length=64, null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "ingest_line_match"
        constraints = [
            models.UniqueConstraint(fields=["line", "entry_id"], name="match_line_entry_unique"),
            models.CheckConstraint(
                condition=Q(state__in=["proposed", "confirmed", "rejected", "auto_confirmed"]),
                name="match_state_valid",
            ),
        ]


class ReviewItem(Stamped):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    import_obj = models.ForeignKey(
        Import, on_delete=models.PROTECT, related_name="review_items", db_column="import_id"
    )
    reason = models.CharField(max_length=30)
    detail = models.JSONField(default=dict)
    state = models.CharField(max_length=8, default="open")
    resolved_by = models.CharField(max_length=64, null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "ingest_review_item"
        constraints = [
            models.UniqueConstraint(
                fields=["import_obj", "reason"],
                condition=Q(state="open"),
                name="review_one_open_per_reason",
            )
        ]


class Reader(Stamped):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    key = models.TextField()
    name = models.TextField()
    kind = models.CharField(max_length=10)  # household | mapping
    institution_code = models.TextField(null=True, blank=True)
    statement_type = models.CharField(max_length=12)
    account_id = models.UUIDField(null=True, blank=True)
    layout_signature = models.CharField(max_length=64, null=True, blank=True)
    status = models.CharField(max_length=10, default="active")
    current_version = models.IntegerField(default=1)

    class Meta:
        db_table = "ingest_reader"
        constraints = [
            models.UniqueConstraint(fields=["tenant_id", "key"], name="reader_key_unique"),
            models.CheckConstraint(
                condition=Q(status__in=["active", "needs_fix", "retired"]), name="reader_status"
            ),
        ]


class ReaderVersion(Stamped):
    """Append-only (trigger)."""

    reader = models.ForeignKey(Reader, on_delete=models.PROTECT, related_name="versions")
    version = models.IntegerField()
    definition = models.JSONField()
    definition_sha256 = models.CharField(max_length=64)
    schema_version = models.IntegerField(default=1)
    submitted_by = models.TextField()
    samples_passed = models.IntegerField(default=0)
    note = models.TextField(default="")

    class Meta:
        db_table = "ingest_reader_version"
        constraints = [
            models.UniqueConstraint(fields=["reader", "version"], name="reader_version_unique")
        ]


class ReaderSample(Stamped):
    reader = models.ForeignKey(Reader, on_delete=models.PROTECT, related_name="samples")
    import_obj = models.ForeignKey(Import, on_delete=models.PROTECT, db_column="import_id")
    added_in_version = models.IntegerField()
    role = models.CharField(max_length=10, default="original")
    expected_summary = models.JSONField(default=dict)

    class Meta:
        db_table = "ingest_reader_sample"
        constraints = [
            models.UniqueConstraint(fields=["reader", "import_obj"], name="sample_unique")
        ]


class AccountImportSetting(Stamped):
    account_id = models.UUIDField()
    auto_post = models.BooleanField(default=True)
    default_issuer_hint = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "ingest_account_setting"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "account_id"], name="setting_account_unique"
            )
        ]


class MailboxConnection(Stamped):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    owner_person_id = models.UUIDField()
    provider = models.CharField(max_length=8)  # gmail | outlook | imap
    address = models.TextField()
    status = models.CharField(max_length=16, default="active")
    credential_kind = models.CharField(max_length=14)  # oauth_refresh | app_password
    wrapped_credential = models.BinaryField(null=True, blank=True)
    imap_host = models.TextField(null=True, blank=True)
    imap_port = models.IntegerField(null=True, blank=True)
    start_date = models.DateField()
    folders = ArrayField(models.TextField(), default=list)
    store_other_attachments = models.BooleanField(default=False)
    last_collected_at = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(null=True, blank=True)
    cursor = models.JSONField(default=dict)
    disconnected_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "ingest_mailbox"
        constraints = [
            models.CheckConstraint(
                condition=Q(provider__in=["gmail", "outlook", "imap"]), name="mailbox_provider"
            ),
            models.CheckConstraint(
                condition=Q(credential_kind__in=["oauth_refresh", "app_password"]),
                name="mailbox_credential_kind",
            ),
            models.CheckConstraint(
                condition=Q(status__in=["active", "needs_reconnect", "disconnected", "error"]),
                name="mailbox_status",
            ),
        ]


class MailboxSender(Stamped):
    mailbox = models.ForeignKey(MailboxConnection, on_delete=models.PROTECT, related_name="senders")
    sender_address = models.TextField()
    institution_code = models.TextField(null=True, blank=True)
    accepts = models.CharField(max_length=10, default="statements")

    class Meta:
        db_table = "ingest_mailbox_sender"
        constraints = [
            models.UniqueConstraint(fields=["mailbox", "sender_address"], name="sender_unique"),
            models.CheckConstraint(
                condition=Q(accepts__in=["statements", "alerts", "both"]), name="sender_accepts"
            ),
        ]


class MailMessage(Stamped):
    mailbox = models.ForeignKey(
        MailboxConnection, on_delete=models.PROTECT, related_name="messages"
    )
    provider_message_id = models.TextField()
    sender = models.TextField()
    received_at = models.DateTimeField()
    decision = models.CharField(max_length=14)
    import_id = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "ingest_mail_message"
        constraints = [
            models.UniqueConstraint(
                fields=["mailbox", "provider_message_id"], name="message_unique"
            ),
            models.CheckConstraint(
                condition=Q(decision__in=["imported", "alert", "ignored", "rejected_auth"]),
                name="message_decision",
            ),
        ]


class AssistantGrant(Stamped):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    client_name = models.TextField()
    scopes = ArrayField(models.TextField(), default=list)
    redaction = models.CharField(max_length=8, default="standard")
    token_hash = models.CharField(max_length=64, unique=True)
    granted_by = models.CharField(max_length=64)
    granted_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)
    last_used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "ingest_assistant_grant"
        constraints = [
            models.CheckConstraint(
                condition=Q(redaction__in=["standard", "strict"]), name="grant_redaction"
            )
        ]


class AiReadingSetting(Stamped):
    enabled = models.BooleanField(default=False)
    provider = models.CharField(max_length=20, default="anthropic")
    base_url = models.TextField(null=True, blank=True)
    model = models.TextField(default="")
    wrapped_api_key = models.BinaryField(null=True, blank=True)

    class Meta:
        db_table = "ingest_ai_setting"
        constraints = [models.UniqueConstraint(fields=["tenant_id"], name="ai_setting_tenant")]


class AiReadingUsage(Stamped):
    import_obj = models.ForeignKey(Import, on_delete=models.PROTECT, db_column="import_id")
    provider = models.CharField(max_length=20)
    model = models.TextField()
    input_tokens = models.IntegerField(default=0)
    output_tokens = models.IntegerField(default=0)
    redactions_applied = models.IntegerField(default=0)

    class Meta:
        db_table = "ingest_ai_usage"
