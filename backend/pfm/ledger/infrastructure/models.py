"""Ledger tables (data-model.md, Ledger module). Invariants are also enforced by DB triggers."""

from django.db import models
from django.db.models import Q

from pfm.common.ids import uuid7
from pfm.common.tenancy import TenantOwnedModel


class LedgerAccount(TenantOwnedModel):
    class Type(models.TextChoices):
        ASSET = "asset"
        LIABILITY = "liability"
        EQUITY = "equity"
        INCOME = "income"
        EXPENSE = "expense"

    class State(models.TextChoices):
        ACTIVE = "active"
        CLOSED = "closed"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    code = models.CharField(max_length=64)
    name = models.CharField(max_length=200)
    type = models.CharField(max_length=10, choices=Type.choices)
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT)
    currency = models.CharField(max_length=3, default="INR")
    state = models.CharField(max_length=10, choices=State.choices, default=State.ACTIVE)
    is_system = models.BooleanField(default=False)
    external_ref = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "ledger_account"
        constraints = [
            models.UniqueConstraint(fields=["tenant_id", "code"], name="ledger_account_code_unique")
        ]


class LedgerAccountParty(TenantOwnedModel):
    class Relation(models.TextChoices):
        HOLDER = "holder"
        RESPONSIBLE = "responsible"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    ledger_account = models.ForeignKey(LedgerAccount, on_delete=models.PROTECT)
    person_id = models.UUIDField()
    relation = models.CharField(max_length=12, choices=Relation.choices)

    class Meta:
        db_table = "ledger_account_party"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "ledger_account", "person_id"], name="account_party_unique"
            )
        ]


class JournalEntry(TenantOwnedModel):
    class Kind(models.TextChoices):
        INCOME = "income"
        EXPENSE = "expense"
        TRANSFER = "transfer"
        SPLIT = "split"
        OPENING_BALANCE = "opening_balance"
        JOURNAL = "journal"
        ADJUSTMENT = "adjustment"
        REVERSAL = "reversal"
        RECLASSIFICATION = "reclassification"
        EXCHANGE = "exchange"

    class State(models.TextChoices):
        DRAFT = "draft"
        POSTED = "posted"

    class SourceType(models.TextChoices):
        OWNER_ENTRY = "owner_entry"
        DOCUMENT = "document"
        FEATURE = "feature"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    entry_date = models.DateField()
    description = models.TextField()
    kind = models.CharField(max_length=20, choices=Kind.choices)
    state = models.CharField(max_length=10, choices=State.choices, default=State.DRAFT)
    posted_at = models.DateTimeField(null=True, blank=True)
    posted_by = models.CharField(max_length=64, blank=True)
    source_type = models.CharField(max_length=12, choices=SourceType.choices)
    source_ref = models.JSONField(default=dict)
    reverses_entry = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="reversed_by"
    )
    correction_group_id = models.UUIDField(null=True, blank=True)
    reference_period_note = models.TextField(blank=True)
    reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64)

    class Meta:
        db_table = "journal_entry"
        constraints = [
            models.UniqueConstraint(
                fields=["reverses_entry"],
                condition=Q(reverses_entry__isnull=False),
                name="journal_entry_reversed_once",
            )
        ]
        indexes = [models.Index(fields=["tenant_id", "entry_date"])]


class JournalLine(TenantOwnedModel):
    class Side(models.TextChoices):
        DEBIT = "D"
        CREDIT = "C"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    entry = models.ForeignKey(JournalEntry, on_delete=models.PROTECT, related_name="lines")
    line_no = models.PositiveSmallIntegerField()
    ledger_account = models.ForeignKey(
        LedgerAccount, on_delete=models.PROTECT, related_name="lines"
    )
    side = models.CharField(max_length=1, choices=Side.choices)
    amount = models.DecimalField(max_digits=19, decimal_places=4)
    currency = models.CharField(max_length=3)
    original_amount = models.DecimalField(max_digits=19, decimal_places=4, null=True, blank=True)
    original_currency = models.CharField(max_length=3, blank=True)
    exchange_rate = models.DecimalField(max_digits=20, decimal_places=10, null=True, blank=True)
    counterparty_person_id = models.UUIDField(null=True, blank=True)
    memo = models.TextField(blank=True)

    class Meta:
        db_table = "journal_line"
        constraints = [
            models.UniqueConstraint(fields=["entry", "line_no"], name="journal_line_no_unique"),
            models.CheckConstraint(condition=Q(amount__gt=0), name="journal_line_amount_positive"),
        ]
        indexes = [
            models.Index(fields=["tenant_id", "ledger_account"], name="journal_line_account"),
            # the balance trigger and every entry view look lines up by entry; with row-level
            # security the planner needs tenant and entry in one index or it scans the tenant
            models.Index(fields=["tenant_id", "entry"], name="journal_line_entry"),
        ]


class EntryStatus(TenantOwnedModel):
    class Status(models.TextChoices):
        VERIFIED = "Verified"
        DERIVED = "Derived"
        INFERRED = "Inferred"
        UNKNOWN = "Unknown"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    entry = models.ForeignKey(JournalEntry, on_delete=models.PROTECT, related_name="statuses")
    status = models.CharField(max_length=10, choices=Status.choices)
    reason = models.TextField()
    evidence_ref = models.JSONField(null=True, blank=True)
    recorded_at = models.DateTimeField()
    recorded_by = models.CharField(max_length=64)

    class Meta:
        db_table = "entry_status"


class Category(TenantOwnedModel):
    class Kind(models.TextChoices):
        INCOME = "income"
        EXPENSE = "expense"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    name = models.CharField(max_length=120)
    parent = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="children"
    )
    kind = models.CharField(max_length=10, choices=Kind.choices)
    is_uncategorised = models.BooleanField(default=False)
    active = models.BooleanField(default=True)
    template_ref = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "category"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "parent", "name"],
                name="category_name_unique_among_siblings",
                nulls_distinct=False,
            ),
            models.UniqueConstraint(
                fields=["tenant_id", "kind"],
                condition=Q(is_uncategorised=True),
                name="category_one_uncategorised_per_kind",
            ),
        ]


class CategoryVersion(TenantOwnedModel):
    """Append-only history of a category's name, parent and active flag (F11 decision Q8).

    A category that was never changed has no rows: its current state is its only state. The first
    change writes the state before it (at the category's creation time), then the new state."""

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="versions")
    version = models.PositiveIntegerField()
    name = models.CharField(max_length=120)
    parent_id = models.UUIDField(null=True, blank=True)
    active = models.BooleanField()
    recorded_at = models.DateTimeField()

    class Meta:
        db_table = "category_version"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "category", "version"], name="category_version_unique"
            )
        ]


class CategoryTag(TenantOwnedModel):
    class Source(models.TextChoices):
        OWNER = "owner"
        MEMBER = "member"
        RULE = "rule"
        IMPORT = "import"
        ASSISTANT = "assistant"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    line = models.ForeignKey(JournalLine, on_delete=models.PROTECT, related_name="tags")
    version = models.PositiveIntegerField()
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="tags")
    source = models.CharField(max_length=10, choices=Source.choices)
    rule_id = models.UUIDField(null=True, blank=True)
    confidence = models.DecimalField(max_digits=5, decimal_places=4, null=True, blank=True)
    recorded_at = models.DateTimeField()
    recorded_by = models.CharField(max_length=64)

    class Meta:
        db_table = "category_tag"
        constraints = [
            models.UniqueConstraint(fields=["line", "version"], name="category_tag_version_unique"),
            models.CheckConstraint(
                condition=~Q(source="rule")
                | (Q(rule_id__isnull=False) & Q(confidence__isnull=False)),
                name="category_tag_rule_needs_rule_and_confidence",
            ),
        ]


class EntryLink(TenantOwnedModel):
    """Append-only link between two entries (data-model.md EntryLink.link_type)."""

    class LinkType(models.TextChoices):
        TRANSFER_COUNTERPART = "transfer_counterpart"
        RECLASSIFIES = "reclassifies"
        REPLACES = "replaces"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    from_entry = models.ForeignKey(JournalEntry, on_delete=models.PROTECT, related_name="links_out")
    to_entry = models.ForeignKey(JournalEntry, on_delete=models.PROTECT, related_name="links_in")
    link_type = models.CharField(max_length=24, choices=LinkType.choices)
    # Set on an "unlink" row: the link it undoes. A link is current when no row unlinks it.
    unlinks_link = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="unlinked_by"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64)

    class Meta:
        db_table = "entry_link"
        constraints = [
            # Counterpart links can be undone and made again, and an unlink is its own row, so the
            # uniqueness applies to the other link types and never to unlink rows.
            models.UniqueConstraint(
                fields=["from_entry", "to_entry", "link_type"],
                condition=Q(unlinks_link__isnull=True) & ~Q(link_type="transfer_counterpart"),
                name="entry_link_unique",
            ),
            models.CheckConstraint(
                condition=~Q(from_entry=models.F("to_entry")), name="entry_link_not_self"
            ),
        ]


class RecurringItem(TenantOwnedModel):
    """A repeating income, expense or transfer that produces expected entries (FR-024)."""

    class Kind(models.TextChoices):
        INCOME = "income"
        EXPENSE = "expense"
        TRANSFER = "transfer"

    class Frequency(models.TextChoices):
        WEEKLY = "weekly"
        MONTHLY = "monthly"
        QUARTERLY = "quarterly"
        YEARLY = "yearly"
        EVERY_N_DAYS = "every_n_days"
        EVERY_N_MONTHS = "every_n_months"

    class State(models.TextChoices):
        ACTIVE = "active"
        ENDED = "ended"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    name = models.TextField()
    kind = models.CharField(max_length=10, choices=Kind.choices)
    amount = models.DecimalField(max_digits=19, decimal_places=4, null=True, blank=True)
    currency = models.CharField(max_length=3)
    from_account = models.ForeignKey(
        LedgerAccount,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="recurring_from",
    )
    to_account = models.ForeignKey(
        LedgerAccount, null=True, blank=True, on_delete=models.PROTECT, related_name="recurring_to"
    )
    category = models.ForeignKey("Category", null=True, blank=True, on_delete=models.PROTECT)
    frequency = models.CharField(max_length=16, choices=Frequency.choices)
    interval_n = models.IntegerField(null=True, blank=True)
    anchor_day = models.IntegerField(null=True, blank=True)
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    occurrence_limit = models.IntegerField(null=True, blank=True)
    state = models.CharField(max_length=8, choices=State.choices, default=State.ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "recurring_item"


class ExpectedEntry(TenantOwnedModel):
    """One expected occurrence. Never part of the journal, so never part of any balance (FR-025)."""

    class State(models.TextChoices):
        UPCOMING = "upcoming"
        FULFILLED = "fulfilled"
        SKIPPED = "skipped"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    recurring_item = models.ForeignKey(
        RecurringItem, on_delete=models.CASCADE, related_name="expected"
    )
    occurrence_date = models.DateField()
    expected_amount = models.DecimalField(max_digits=19, decimal_places=4, null=True, blank=True)
    state = models.CharField(max_length=10, choices=State.choices, default=State.UPCOMING)
    fulfilled_entry = models.ForeignKey(
        JournalEntry, null=True, blank=True, on_delete=models.PROTECT, related_name="fulfils"
    )
    difference = models.DecimalField(max_digits=19, decimal_places=4, null=True, blank=True)

    class Meta:
        db_table = "expected_entry"
        constraints = [
            models.UniqueConstraint(
                fields=["recurring_item", "occurrence_date"], name="expected_entry_once_per_date"
            )
        ]
        indexes = [models.Index(fields=["tenant_id", "occurrence_date"])]


class EntryAttachment(TenantOwnedModel):
    """Links a stored document (pfm.documents) to an entry (FR-029)."""

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    entry = models.ForeignKey(JournalEntry, on_delete=models.PROTECT, related_name="attachments")
    document_id = models.UUIDField()  # foreign key to document(id) is added in the migration
    is_evidence = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64)

    class Meta:
        db_table = "entry_attachment"
        constraints = [
            models.UniqueConstraint(fields=["entry", "document_id"], name="entry_attachment_unique")
        ]


class EntryNote(TenantOwnedModel):
    """Free-text note on an entry. Every edit is a new version; nothing is overwritten (FR-030)."""

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    entry = models.ForeignKey(JournalEntry, on_delete=models.PROTECT, related_name="notes")
    version = models.IntegerField()
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64)

    class Meta:
        db_table = "entry_note"
        constraints = [
            models.UniqueConstraint(fields=["entry", "version"], name="entry_note_version")
        ]


class Period(TenantOwnedModel):
    """A calendar month the owner has locked. Months with no row are open (FR-031)."""

    class State(models.TextChoices):
        OPEN = "open"
        LOCKED = "locked"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    month = models.CharField(max_length=7)  # YYYY-MM
    state = models.CharField(max_length=6, choices=State.choices, default=State.OPEN)
    reconciled_prompted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "period"
        constraints = [models.UniqueConstraint(fields=["tenant_id", "month"], name="period_month")]


class PeriodEvent(TenantOwnedModel):
    """Append-only record of each lock and unlock."""

    class Action(models.TextChoices):
        LOCK = "lock"
        UNLOCK = "unlock"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    period = models.ForeignKey(Period, on_delete=models.PROTECT, related_name="events")
    action = models.CharField(max_length=6, choices=Action.choices)
    by = models.CharField(max_length=64)
    reason = models.TextField(blank=True)
    reauthenticated_at = models.DateTimeField(null=True, blank=True)
    at = models.DateTimeField()

    class Meta:
        db_table = "period_event"


class EntryReference(TenantOwnedModel):
    """A normalised payment reference on an entry (UPI RRN, UTR, ...). Append-only (F02 R2)."""

    class Kind(models.TextChoices):
        UPI_RRN = "upi_rrn"
        UTR = "utr"
        IMPS_REF = "imps_ref"
        CHEQUE_NO = "cheque_no"
        OTHER = "other"

    class Source(models.TextChoices):
        OWNER = "owner"
        EXTRACTED = "extracted"
        IMPORT = "import"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    entry = models.ForeignKey(JournalEntry, on_delete=models.PROTECT, related_name="references")
    kind = models.CharField(max_length=12, choices=Kind.choices)
    value = models.TextField()  # upper case, no separators
    source = models.CharField(max_length=10, choices=Source.choices)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64)

    class Meta:
        db_table = "entry_reference"
        indexes = [models.Index(fields=["tenant_id", "value"], name="entry_reference_value")]


class LinePropertyTag(TenantOwnedModel):
    """The property (and unit, tenancy) a line belongs to (F22 R5). Append-only: a line carries
    at most one tag; a correction reverses the entry and posts a new tagged one."""

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    line = models.OneToOneField(JournalLine, on_delete=models.PROTECT, related_name="property_tag")
    property_id = models.UUIDField(db_index=True)
    unit_id = models.UUIDField(null=True, blank=True)
    tenancy_id = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "line_property_tag"
