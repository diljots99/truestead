"""Accounts tables (data-model.md, accounts module). No table here stores a live balance."""

from __future__ import annotations

from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower

from pfm.common.ids import uuid7
from pfm.common.tenancy import TenantOwnedModel


class Institution(models.Model):
    """Shared, versioned reference data: read-only to the application role (research R14)."""

    class Kind(models.TextChoices):
        BANK = "bank"
        SMALL_FINANCE_BANK = "small_finance_bank"
        PAYMENTS_BANK = "payments_bank"
        CARD_ISSUER = "card_issuer"
        NBFC = "nbfc"
        POST_OFFICE = "post_office"
        WALLET_PROVIDER = "wallet_provider"

    code = models.CharField(max_length=32, primary_key=True)
    name = models.TextField()
    short_name = models.TextField()
    kind = models.CharField(max_length=20, choices=Kind.choices)
    ifsc_prefix = models.CharField(max_length=4, null=True, blank=True)
    active = models.BooleanField(default=True)
    dataset_version = models.CharField(max_length=40)

    class Meta:
        db_table = "institution"


class CustomInstitution(TenantOwnedModel):
    """An institution the household added because it is not in the shared list."""

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    name = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64)

    class Meta:
        db_table = "custom_institution"
        constraints = [
            models.UniqueConstraint(
                "tenant_id", Lower("name"), name="custom_institution_name_unique"
            )
        ]


class AccountKeyring(TenantOwnedModel):
    """A household's account-number keys, by version, stored only wrapped. Rows are added only."""

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    version = models.IntegerField()
    wrapped_data_key = models.BinaryField()
    wrapped_index_key = models.BinaryField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "account_keyring"
        constraints = [
            models.UniqueConstraint(fields=["tenant_id", "version"], name="account_keyring_version")
        ]


class FinancialAccount(TenantOwnedModel):
    """A real-world account: savings, card, wallet, deposit. Backed by one ledger account."""

    class Type(models.TextChoices):
        SAVINGS = "savings"
        CURRENT = "current"
        SALARY = "salary"
        CASH_WALLET = "cash_wallet"
        PREPAID_WALLET = "prepaid_wallet"
        CREDIT_CARD = "credit_card"
        FIXED_DEPOSIT = "fixed_deposit"
        RECURRING_DEPOSIT = "recurring_deposit"

    class State(models.TextChoices):
        OPEN = "open"
        ACTIVE = "active"
        DORMANT = "dormant"
        CLOSED = "closed"
        REPLACED = "replaced"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    type = models.CharField(max_length=20, choices=Type.choices)
    institution = models.ForeignKey(
        Institution, null=True, blank=True, on_delete=models.PROTECT, db_column="institution_code"
    )
    custom_institution = models.ForeignKey(
        CustomInstitution, null=True, blank=True, on_delete=models.PROTECT
    )
    nickname = models.TextField()
    currency = models.CharField(max_length=3)
    ledger_account_id = models.UUIDField(
        unique=True
    )  # foreign key to ledger_account in the migration
    last4 = models.CharField(max_length=4, null=True, blank=True)
    number_ciphertext = models.BinaryField(null=True, blank=True)
    number_index = models.CharField(max_length=64, null=True, blank=True)
    key_version = models.IntegerField(null=True, blank=True)
    open_date = models.DateField()
    close_date = models.DateField(null=True, blank=True)
    opening_balance_known = models.BooleanField(default=False)
    state = models.CharField(max_length=10, choices=State.choices, default=State.OPEN)
    successor = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="predecessors"
    )
    statements_expected = models.BooleanField(default=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64)

    class Meta:
        db_table = "financial_account"
        constraints = [
            # exactly one institution, except a cash wallet which may have neither
            models.CheckConstraint(
                condition=(
                    Q(institution__isnull=False, custom_institution__isnull=True)
                    | Q(institution__isnull=True, custom_institution__isnull=False)
                    | Q(
                        type="cash_wallet",
                        institution__isnull=True,
                        custom_institution__isnull=True,
                    )
                ),
                name="financial_account_one_institution",
            ),
            # the encrypted number, its index and its key version travel together, with last4
            models.CheckConstraint(
                condition=(
                    Q(
                        number_ciphertext__isnull=True,
                        number_index__isnull=True,
                        key_version__isnull=True,
                    )
                    | (
                        Q(
                            number_ciphertext__isnull=False,
                            number_index__isnull=False,
                            key_version__isnull=False,
                        )
                        & Q(last4__isnull=False)
                    )
                ),
                name="financial_account_number_fields",
            ),
            models.UniqueConstraint(
                "tenant_id",
                Lower("nickname"),
                condition=~Q(state__in=["closed", "replaced"]),
                name="financial_account_nickname_unique",
            ),
        ]
        indexes = [
            models.Index(fields=["tenant_id", "number_index"], name="financial_account_number")
        ]


class CreditCardDetails(TenantOwnedModel):
    """Credit limit and network for a card. Billing and statements come with F19."""

    class Network(models.TextChoices):
        VISA = "visa"
        MASTERCARD = "mastercard"
        RUPAY = "rupay"
        AMEX = "amex"
        DINERS = "diners"
        OTHER = "other"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    account = models.OneToOneField(FinancialAccount, on_delete=models.PROTECT, related_name="card")
    credit_limit = models.DecimalField(max_digits=19, decimal_places=4)
    network = models.CharField(max_length=12, choices=Network.choices, null=True, blank=True)

    class Meta:
        db_table = "credit_card_details"
        constraints = [
            models.CheckConstraint(
                condition=Q(credit_limit__gte=0), name="credit_limit_not_negative"
            )
        ]


class HoldingVersion(TenantOwnedModel):
    """The share set for an account from a date. Append-only: a change adds a new version."""

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    account = models.ForeignKey(FinancialAccount, on_delete=models.PROTECT, related_name="versions")
    effective_from = models.DateField()
    reason = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64)

    class Meta:
        db_table = "holding_version"
        constraints = [
            models.UniqueConstraint(
                fields=["account", "effective_from"], name="holding_version_account_date"
            )
        ]


class HoldingShare(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    version = models.ForeignKey(HoldingVersion, on_delete=models.PROTECT, related_name="shares")
    person_id = models.UUIDField()  # foreign key to person(id) is added in the migration
    legal_pct = models.DecimalField(max_digits=9, decimal_places=6)
    responsibility_pct = models.DecimalField(max_digits=9, decimal_places=6)

    class Meta:
        db_table = "holding_share"
        constraints = [
            models.UniqueConstraint(fields=["version", "person_id"], name="holding_share_person"),
            models.CheckConstraint(
                condition=Q(legal_pct__gte=0, legal_pct__lte=100)
                & Q(responsibility_pct__gte=0, responsibility_pct__lte=100),
                name="holding_share_range",
            ),
        ]


class Statement(TenantOwnedModel):
    """A bank or card statement for a period. Its state changes; the history is StatementEvent."""

    class State(models.TextChoices):
        RECEIVED = "received"
        RECONCILED = "reconciled"
        BROKEN = "broken"
        SUPERSEDED = "superseded"

    class Source(models.TextChoices):
        MANUAL = "manual"
        IMPORT = "import"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    account = models.ForeignKey(
        FinancialAccount, on_delete=models.PROTECT, related_name="statements"
    )
    period_start = models.DateField()
    period_end = models.DateField()
    opening_balance = models.DecimalField(max_digits=19, decimal_places=4)
    closing_balance = models.DecimalField(max_digits=19, decimal_places=4)
    currency = models.CharField(max_length=3)
    document_id = models.UUIDField(
        null=True, blank=True
    )  # foreign key to document(id) in the migration
    state = models.CharField(max_length=12, choices=State.choices, default=State.RECEIVED)
    supersedes = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="superseded_by"
    )
    chain_gap_amount = models.DecimalField(max_digits=19, decimal_places=4, null=True, blank=True)
    date_gap_days = models.IntegerField(null=True, blank=True)
    source = models.CharField(max_length=8, choices=Source.choices, default=Source.MANUAL)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64)

    class Meta:
        db_table = "statement"
        constraints = [
            models.CheckConstraint(
                condition=Q(period_start__lte=models.F("period_end")), name="statement_period_order"
            )
        ]
        indexes = [
            models.Index(
                fields=["tenant_id", "account", "period_end"], name="statement_account_end"
            )
        ]


class StatementEvent(TenantOwnedModel):
    """Append-only history of a statement: created, reconciled, broken, ..."""

    class Action(models.TextChoices):
        CREATED = "created"
        RECONCILED = "reconciled"
        UNRECONCILED = "unreconciled"
        BROKEN = "broken"
        SUPERSEDED = "superseded"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    statement = models.ForeignKey(Statement, on_delete=models.PROTECT, related_name="events")
    action = models.CharField(max_length=12, choices=Action.choices)
    cause_entry_id = models.UUIDField(null=True, blank=True)  # foreign key to journal_entry(id)
    difference = models.DecimalField(max_digits=19, decimal_places=4, null=True, blank=True)
    reason = models.TextField(null=True, blank=True)
    recorded_at = models.DateTimeField()
    recorded_by = models.CharField(max_length=64)

    class Meta:
        db_table = "statement_event"


class ClearedMark(TenantOwnedModel):
    """A ledger line ticked as appearing on a statement. Workflow state, not a financial fact."""

    class Kind(models.TextChoices):
        CLEARED = "cleared"
        EXPLAINED = "explained"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    statement = models.ForeignKey(Statement, on_delete=models.CASCADE, related_name="marks")
    journal_line_id = models.UUIDField()  # foreign key to journal_line(id) in the migration
    kind = models.CharField(max_length=10, choices=Kind.choices)
    reason = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64)

    class Meta:
        db_table = "cleared_mark"
        constraints = [
            models.UniqueConstraint(
                fields=["statement", "journal_line_id"], name="cleared_mark_line"
            ),
            models.CheckConstraint(
                condition=Q(kind="cleared") | Q(reason__isnull=False), name="explained_needs_reason"
            ),
        ]
