"""Accounts tables (data-model.md, accounts module). No table here stores a live balance."""

from __future__ import annotations

from django.contrib.postgres.fields import ArrayField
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
        LOAN = "loan"  # F05: a loan taken (liability)
        LOAN_RECEIVABLE = "loan_receivable"  # F05: a loan given to a person (asset)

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


class AdditionalViewer(TenantOwnedModel):
    """A person who may see a whole account without holding it, for example an add-on card
    holder (party source `add_on_viewer`, F19 OQ-5)."""

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    account = models.ForeignKey(
        FinancialAccount, on_delete=models.PROTECT, related_name="additional_viewers"
    )
    person_id = models.UUIDField()  # foreign key to person(id) is added in the migration
    source = models.CharField(max_length=16, default="add_on_viewer")

    class Meta:
        db_table = "account_additional_viewer"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "account", "person_id"], name="additional_viewer_unique"
            )
        ]


class UpiId(TenantOwnedModel):
    """A UPI id (stored trimmed, lower case), held by one of the household's accounts or by one
    counterparty person (spec 024). The person is a plain id: the payee table is not this module's.
    """

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    value = models.CharField(max_length=120)
    account = models.ForeignKey(
        FinancialAccount, null=True, blank=True, on_delete=models.PROTECT, related_name="upi_ids"
    )
    payee_id = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "account_upi_id"
        constraints = [
            models.UniqueConstraint(fields=["tenant_id", "value"], name="upi_id_unique"),
            models.CheckConstraint(
                condition=Q(account__isnull=False, payee_id__isnull=True)
                | Q(account__isnull=True, payee_id__isnull=False),
                name="upi_id_one_holder",
            ),
        ]
        indexes = [models.Index(fields=["tenant_id", "payee_id"], name="upi_id_payee")]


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


class AccountSettings(TenantOwnedModel):
    """One row per household: how closely two entries must agree to be proposed as a transfer."""

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    transfer_window_days = models.IntegerField(default=3)
    fee_tolerance_amount = models.DecimalField(max_digits=19, decimal_places=4, default=500)
    fee_tolerance_pct = models.DecimalField(max_digits=5, decimal_places=2, default=1)
    fx_tolerance_pct = models.DecimalField(max_digits=5, decimal_places=2, default=3)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "account_settings"
        constraints = [
            models.UniqueConstraint(fields=["tenant_id"], name="account_settings_one_per_tenant"),
            models.CheckConstraint(
                condition=Q(transfer_window_days__gte=0) & Q(transfer_window_days__lte=10),
                name="transfer_window_range",
            ),
            models.CheckConstraint(
                condition=Q(fee_tolerance_amount__gte=0)
                & Q(fee_tolerance_pct__gte=0)
                & Q(fx_tolerance_pct__gte=0),
                name="tolerances_not_negative",
            ),
        ]


class TransferProposal(TenantOwnedModel):
    """A suggested pairing of two entries as one transfer. Never changes the ledger by itself."""

    class Kind(models.TextChoices):
        TRANSFER = "transfer"
        CURRENCY_EXCHANGE = "currency_exchange"

    class State(models.TextChoices):
        OPEN = "open"
        CONFIRMED = "confirmed"
        DISMISSED = "dismissed"
        STALE = "stale"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    outflow_line_id = models.UUIDField()  # foreign key to journal_line(id) in the migration
    inflow_line_id = models.UUIDField()  # foreign key to journal_line(id) in the migration
    outflow_account = models.ForeignKey(
        FinancialAccount, on_delete=models.PROTECT, related_name="+"
    )
    inflow_account = models.ForeignKey(FinancialAccount, on_delete=models.PROTECT, related_name="+")
    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.TRANSFER)
    fee_difference = models.DecimalField(max_digits=19, decimal_places=4, null=True, blank=True)
    implied_rate = models.DecimalField(max_digits=20, decimal_places=10, null=True, blank=True)
    reasons = models.JSONField(default=list)
    state = models.CharField(max_length=10, choices=State.choices, default=State.OPEN)
    created_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.CharField(max_length=64, null=True, blank=True)

    class Meta:
        db_table = "transfer_proposal"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "outflow_line_id", "inflow_line_id"],
                name="transfer_proposal_pair",
            ),
            models.CheckConstraint(
                condition=~Q(outflow_account=models.F("inflow_account")),
                name="transfer_proposal_two_accounts",
            ),
        ]
        indexes = [
            models.Index(fields=["tenant_id", "state"], name="transfer_proposal_state"),
            models.Index(fields=["tenant_id", "outflow_line_id"], name="transfer_proposal_out"),
            models.Index(fields=["tenant_id", "inflow_line_id"], name="transfer_proposal_in"),
        ]


class TransferMatch(TenantOwnedModel):
    """Two entries linked as one transfer, and everything done to link them."""

    class Method(models.TextChoices):
        AUTO = "auto"
        PROPOSAL = "proposal"
        MANUAL = "manual"

    class State(models.TextChoices):
        LINKED = "linked"
        UNLINKED = "unlinked"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    outflow_entry_id = models.UUIDField()  # foreign key to journal_entry(id) in the migration
    inflow_entry_id = models.UUIDField()  # foreign key to journal_entry(id) in the migration
    entry_link_id = models.UUIDField()  # foreign key to entry_link(id) in the migration
    method = models.CharField(max_length=10, choices=Method.choices)
    kind = models.CharField(
        max_length=20, choices=TransferProposal.Kind.choices, default=TransferProposal.Kind.TRANSFER
    )
    proposal = models.ForeignKey(
        TransferProposal, null=True, blank=True, on_delete=models.PROTECT, related_name="matches"
    )
    fee_entry_id = models.UUIDField(null=True, blank=True)
    reclassification_entry_ids = ArrayField(models.UUIDField(), default=list)
    realised_fx_entry_id = models.UUIDField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    state = models.CharField(max_length=10, choices=State.choices, default=State.LINKED)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64)

    class Meta:
        db_table = "transfer_match"
        indexes = [
            models.Index(fields=["tenant_id", "state", "method"], name="transfer_match_list")
        ]


class TransferMatchEvent(TenantOwnedModel):
    """Append-only history of a match: linked, reviewed, unlinked."""

    class Action(models.TextChoices):
        LINKED = "linked"
        REVIEWED = "reviewed"
        UNLINKED = "unlinked"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    match = models.ForeignKey(TransferMatch, on_delete=models.PROTECT, related_name="events")
    action = models.CharField(max_length=10, choices=Action.choices)
    unlink_entry_link_id = models.UUIDField(null=True, blank=True)
    fee_reversal_entry_id = models.UUIDField(null=True, blank=True)
    reason = models.TextField(null=True, blank=True)
    recorded_at = models.DateTimeField()
    recorded_by = models.CharField(max_length=64)

    class Meta:
        db_table = "transfer_match_event"


class DepositTerms(TenantOwnedModel):
    """The terms of a fixed or recurring deposit. The projection is computed, never stored."""

    class Kind(models.TextChoices):
        FD = "fd"
        RD = "rd"

    class Compounding(models.TextChoices):
        QUARTERLY = "quarterly"
        MONTHLY = "monthly"
        HALF_YEARLY = "half_yearly"
        YEARLY = "yearly"
        SIMPLE = "simple"

    class Payout(models.TextChoices):
        CUMULATIVE = "cumulative"
        MONTHLY = "monthly"
        QUARTERLY = "quarterly"
        HALF_YEARLY = "half_yearly"
        YEARLY = "yearly"
        ON_MATURITY = "on_maturity"

    class AutoRenew(models.TextChoices):
        NONE = "none"
        PRINCIPAL = "principal"
        PRINCIPAL_AND_INTEREST = "principal_and_interest"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    account = models.OneToOneField(FinancialAccount, on_delete=models.PROTECT, related_name="terms")
    kind = models.CharField(max_length=2, choices=Kind.choices)
    principal = models.DecimalField(max_digits=19, decimal_places=4, null=True, blank=True)
    instalment = models.DecimalField(max_digits=19, decimal_places=4, null=True, blank=True)
    instalment_frequency = models.CharField(max_length=7, null=True, blank=True)
    rate_pct = models.DecimalField(max_digits=7, decimal_places=4)
    compounding = models.CharField(
        max_length=12, choices=Compounding.choices, default=Compounding.QUARTERLY
    )
    payout = models.CharField(max_length=12, choices=Payout.choices, default=Payout.CUMULATIVE)
    start_date = models.DateField()
    tenure_months = models.IntegerField(null=True, blank=True)
    tenure_days = models.IntegerField(null=True, blank=True)
    maturity_date = models.DateField()
    linked_account = models.ForeignKey(
        FinancialAccount, on_delete=models.PROTECT, related_name="funds_deposits"
    )
    auto_renew = models.CharField(max_length=24, choices=AutoRenew.choices, default=AutoRenew.NONE)
    predecessor = models.ForeignKey(
        FinancialAccount, null=True, blank=True, on_delete=models.PROTECT, related_name="renewals"
    )
    recurring_item_id = models.UUIDField(null=True, blank=True)  # foreign key in the migration
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64)

    class Meta:
        db_table = "deposit_terms"
        constraints = [
            models.CheckConstraint(condition=Q(rate_pct__gt=0), name="deposit_rate_positive"),
            models.CheckConstraint(
                condition=Q(maturity_date__gt=models.F("start_date")), name="deposit_maturity_after"
            ),
            models.CheckConstraint(
                condition=(Q(kind="fd") & Q(principal__gt=0) & Q(instalment__isnull=True))
                | (
                    Q(kind="rd")
                    & Q(instalment__gt=0)
                    & Q(principal__isnull=True)
                    & Q(payout="cumulative")
                ),
                name="deposit_kind_fields",
            ),
        ]
