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
            models.Index(fields=["tenant_id", "ledger_account"], name="journal_line_account")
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
