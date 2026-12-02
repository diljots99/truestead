from django.contrib.postgres.fields import ArrayField
from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVectorField
from django.db import models
from django.db.models import F, Q

from pfm.common.ids import uuid7
from pfm.common.tenancy import TenantOwnedModel


class Document(TenantOwnedModel):
    """A stored file. The bytes are never modified; the plaintext SHA-256 identifies them.

    A database trigger rejects any change to the fingerprint, type, size, storage key, wrapped
    key or creator, except the single transition to `purged` (data-model.md, FR-004).
    """

    class Lifecycle(models.TextChoices):
        ACTIVE = "active"
        IN_BIN = "in_bin"
        PURGED = "purged"
        QUARANTINED = "quarantined"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    sha256 = models.CharField(max_length=64)
    media_type = models.CharField(max_length=128)
    size_bytes = models.BigIntegerField()
    storage_key = models.TextField(null=True, blank=True)
    wrapped_data_key = models.BinaryField(null=True, blank=True)
    original_filename = models.TextField(blank=True)
    lifecycle = models.CharField(max_length=12, choices=Lifecycle.choices, default="active")
    source = models.CharField(max_length=40, default="manual_upload")
    page_count = models.IntegerField(null=True, blank=True)
    is_locked = models.BooleanField(default=False)
    scan_engine = models.TextField(blank=True, default="")
    scanned_at = models.DateTimeField(null=True, blank=True)
    quarantine_reason = models.TextField(null=True, blank=True)
    binned_at = models.DateTimeField(null=True, blank=True)
    binned_by = models.CharField(max_length=64, null=True, blank=True)
    purged_at = models.DateTimeField(null=True, blank=True)
    fixity_checked_at = models.DateTimeField(null=True, blank=True)
    fixity_ok = models.BooleanField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64)

    class Meta:
        db_table = "document"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "sha256"],
                condition=Q(lifecycle="active"),
                name="document_active_sha256_unique",
            ),
            models.CheckConstraint(
                condition=Q(lifecycle__in=["purged", "quarantined"])
                | (Q(storage_key__isnull=False) & Q(wrapped_data_key__isnull=False)),
                name="document_content_present",
            ),
        ]


class DocumentDetail(TenantOwnedModel):
    """Confirmed details only. Unknown is null, never a default (data-model.md)."""

    document = models.OneToOneField(
        Document,
        primary_key=True,
        on_delete=models.PROTECT,
        related_name="detail",
        db_column="document_id",
    )
    doc_type = models.CharField(max_length=40, null=True, blank=True)
    document_date = models.DateField(null=True, blank=True)
    issuer_name = models.TextField(null=True, blank=True)
    issuer_key = models.TextField(null=True, blank=True)
    is_sensitive = models.BooleanField(default=False)
    expires_on = models.DateField(null=True, blank=True)
    renew_by = models.DateField(null=True, blank=True)
    tags = ArrayField(models.CharField(max_length=40), default=list, size=20)
    notes = models.TextField(blank=True, default="")
    supersedes = models.ForeignKey(
        Document,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="superseded_by_detail",
        db_column="supersedes_id",
    )
    details_version = models.IntegerField(default=1)

    class Meta:
        db_table = "document_detail"
        constraints = [
            models.UniqueConstraint(
                fields=["supersedes"],
                condition=Q(supersedes__isnull=False),
                name="document_detail_supersedes_unique",
            ),
            models.CheckConstraint(
                condition=Q(supersedes__isnull=True) | ~Q(supersedes=F("document")),
                name="document_detail_not_self_superseding",
            ),
            models.CheckConstraint(
                condition=Q(renew_by__isnull=True)
                | Q(expires_on__isnull=True)
                | Q(renew_by__lte=F("expires_on")),
                name="document_detail_renew_before_expiry",
            ),
        ]


class DocumentFilename(TenantOwnedModel):
    """Every name a document arrived under (same content, different name)."""

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    document = models.ForeignKey(
        Document, on_delete=models.PROTECT, related_name="filenames", db_column="document_id"
    )
    filename = models.CharField(max_length=255)
    first_seen_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "document_filename"
        constraints = [
            models.UniqueConstraint(
                fields=["document", "filename"], name="document_filename_unique"
            )
        ]


class DocumentLink(TenantOwnedModel):
    """The single home of every document-to-record relationship. No FK on `target_id`."""

    class State(models.TextChoices):
        ACTIVE = "active"
        DOCUMENT_DELETED = "document_deleted"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    document = models.ForeignKey(
        Document, on_delete=models.PROTECT, related_name="links", db_column="document_id"
    )
    target_type = models.CharField(max_length=40)
    target_id = models.UUIDField()
    locator = models.JSONField(null=True, blank=True)
    is_evidence = models.BooleanField(default=False)
    state = models.CharField(max_length=20, choices=State.choices, default="active")
    marker_sha256 = models.CharField(max_length=64, null=True, blank=True)
    marker_doc_type = models.TextField(null=True, blank=True)
    marker_document_date = models.DateField(null=True, blank=True)
    marker_deleted_at = models.DateTimeField(null=True, blank=True)
    marker_deleted_by = models.CharField(max_length=64, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64)

    class Meta:
        db_table = "document_link"
        indexes = [models.Index(fields=["target_type", "target_id"], name="document_link_target")]


class DocumentType(models.Model):
    """Shared, versioned reference data: read-only to the application role (research R12)."""

    class Group(models.TextChoices):
        FINANCIAL = "financial"
        PERSONAL = "personal"

    code = models.CharField(max_length=40, primary_key=True)
    label = models.TextField()
    group = models.CharField(max_length=10, choices=Group.choices)
    sensitive_default = models.BooleanField(default=False)
    has_expiry = models.BooleanField(default=False)
    dataset_version = models.CharField(max_length=40)

    class Meta:
        db_table = "document_type"


class DocumentSuggestion(TenantOwnedModel):
    """A suggested value for the owner to accept. Never read as a fact (FR-009)."""

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    document = models.ForeignKey(
        Document, on_delete=models.PROTECT, related_name="suggestions", db_column="document_id"
    )
    field = models.CharField(max_length=20)
    value = models.TextField()
    confidence = models.CharField(max_length=6)
    source = models.CharField(max_length=60)
    rules_version = models.CharField(max_length=40)

    class Meta:
        db_table = "document_suggestion"


class DocumentText(TenantOwnedModel):
    """Extracted text, sealed under the document's data key. A search aid only (FR-020)."""

    class Status(models.TextChoices):
        PENDING = "pending"
        DONE = "done"
        PARTIAL = "partial"
        FAILED = "failed"
        NO_TEXT = "no_text"
        LOCKED = "locked"

    document = models.OneToOneField(
        Document,
        primary_key=True,
        on_delete=models.PROTECT,
        related_name="text",
        db_column="document_id",
    )
    status = models.CharField(max_length=8, choices=Status.choices, default="pending")
    sealed_text = models.BinaryField(null=True, blank=True)
    pages_done = models.IntegerField(null=True, blank=True)
    pages_total = models.IntegerField(null=True, blank=True)
    failed_pages = ArrayField(models.IntegerField(), default=list)
    engine = models.TextField(blank=True, default="")
    engine_version = models.TextField(blank=True, default="")
    languages = ArrayField(models.CharField(max_length=3), default=list)
    mean_confidence = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    error = models.TextField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "document_text"


class DocumentSearch(TenantOwnedModel):
    """Blind-token search vector: keyed hashes only, no readable word (research R13)."""

    document = models.OneToOneField(
        Document,
        primary_key=True,
        on_delete=models.PROTECT,
        related_name="search",
        db_column="document_id",
    )
    vector = SearchVectorField()
    index_version = models.IntegerField()

    class Meta:
        db_table = "document_search"
        indexes = [GinIndex(fields=["vector"], name="document_search_vector")]


class SavedFilePassword(TenantOwnedModel):
    """A remembered file password, wrapped and scoped to issuer and type. Never shown again."""

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    issuer_key = models.TextField()
    doc_type = models.CharField(max_length=40)
    label = models.CharField(max_length=40)
    wrapped_secret = models.BinaryField()
    last_success_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64)

    class Meta:
        db_table = "saved_file_password"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "issuer_key", "doc_type", "label"],
                name="saved_file_password_label_unique",
            )
        ]


class BackupTombstone(models.Model):
    """An object that was purged; the backup job removes its copy once retention has passed.

    Operational, single-deployment table (not tenant-owned): a SaaS spec would scope it.
    """

    storage_key = models.TextField(primary_key=True)
    purged_at = models.DateTimeField()
    copy_deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "backup_tombstone"


class BackupRun(models.Model):
    """One backup or restore test, for the vault health panel (single-deployment table)."""

    class Kind(models.TextChoices):
        BACKUP = "backup"
        RESTORE_TEST = "restore_test"

    class Status(models.TextChoices):
        RUNNING = "running"
        SUCCEEDED = "succeeded"
        FAILED = "failed"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    kind = models.CharField(max_length=12, choices=Kind.choices)
    status = models.CharField(max_length=10, choices=Status.choices)
    started_at = models.DateTimeField()
    finished_at = models.DateTimeField(null=True, blank=True)
    db_dump_name = models.TextField(null=True, blank=True)
    objects_copied = models.IntegerField(null=True, blank=True)
    documents_checked = models.IntegerField(null=True, blank=True)
    failures = models.IntegerField(default=0)
    reason = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "backup_run"
