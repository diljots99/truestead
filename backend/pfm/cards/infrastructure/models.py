"""Cards tables (data-model.md). Nothing here stores a bill status, balance, utilisation, owed
split, cost total or estimate: only figures copied from a document or entered by the owner, and
point-in-time check results."""

from __future__ import annotations

from typing import Any

from django.db import models
from django.db.models import F, Q

from pfm.common.ids import uuid7
from pfm.common.tenancy import TenantOwnedModel


def money(**options: Any) -> models.DecimalField[Any, Any]:
    """NUMERIC(19,4)."""
    return models.DecimalField(max_digits=19, decimal_places=4, **options)


def rate(**options: Any) -> models.DecimalField[Any, Any]:
    """NUMERIC(20,10)."""
    return models.DecimalField(max_digits=20, decimal_places=10, **options)


class CardProfile(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    account_id = models.UUIDField()  # F02 FinancialAccount; foreign key added in the migration
    variant = models.TextField(null=True, blank=True)
    emi_ledger_account_id = models.UUIDField(null=True, blank=True)
    predecessor = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="successors"
    )
    point_value = money(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "card_profile"
        constraints = [
            models.UniqueConstraint(fields=["tenant_id", "account_id"], name="card_profile_account")
        ]


class CardLimitVersion(TenantOwnedModel):
    class Source(models.TextChoices):
        OWNER = "owner"
        STATEMENT = "statement"
        REGISTRATION = "registration"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    profile = models.ForeignKey(CardProfile, on_delete=models.PROTECT, related_name="limits")
    effective_from = models.DateField()
    limit_amount = money(null=True, blank=True)  # null = unknown, never 0
    source = models.CharField(max_length=12, choices=Source.choices)
    document_id = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "card_limit_version"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "profile", "effective_from"], name="card_limit_day"
            ),
            models.CheckConstraint(
                condition=Q(limit_amount__isnull=True) | Q(limit_amount__gte=0),
                name="card_limit_not_negative",
            ),
        ]


class CardCycleVersion(TenantOwnedModel):
    class Status(models.TextChoices):
        OWNER = "owner"
        PROPOSED = "proposed"
        CONFIRMED = "confirmed"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    profile = models.ForeignKey(CardProfile, on_delete=models.PROTECT, related_name="cycles")
    effective_from = models.DateField()
    statement_day = models.SmallIntegerField()
    due_days = models.SmallIntegerField()
    monthly_rate = rate(null=True, blank=True)
    gst_rate = rate(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "card_cycle_version"
        constraints = [
            models.CheckConstraint(
                condition=Q(statement_day__gte=1, statement_day__lte=31), name="card_cycle_day"
            ),
            models.CheckConstraint(
                condition=Q(due_days__gte=1, due_days__lte=60), name="card_cycle_due_days"
            ),
        ]


class AddOnCard(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    profile = models.ForeignKey(CardProfile, on_delete=models.PROTECT, related_name="add_ons")
    holder_person_id = models.UUIDField()
    last4 = models.CharField(max_length=4)
    active = models.BooleanField(default=True)
    closed_on = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "card_add_on"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "profile", "last4"], name="card_add_on_last4"
            )
        ]


class CardLineHolder(TenantOwnedModel):
    class Source(models.TextChoices):
        STATEMENT = "statement"
        OWNER = "owner"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    entry_id = models.UUIDField()
    add_on = models.ForeignKey(AddOnCard, null=True, blank=True, on_delete=models.PROTECT)
    person_id = models.UUIDField()
    source = models.CharField(max_length=10, choices=Source.choices)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "card_line_holder"
        indexes = [models.Index(fields=["tenant_id", "entry_id"], name="card_line_holder_entry")]


class CardStatement(TenantOwnedModel):
    class Source(models.TextChoices):
        DOCUMENT = "document"
        OWNER = "owner"

    class Identity(models.TextChoices):
        BALANCED = "balanced"
        NOT_CHECKED = "not_checked"

    class Fact(models.TextChoices):
        VERIFIED = "verified"
        DERIVED = "derived"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    profile = models.ForeignKey(CardProfile, on_delete=models.PROTECT, related_name="statements")
    statement_date = models.DateField()
    period_start = models.DateField(null=True, blank=True)
    period_end = models.DateField(null=True, blank=True)
    due_date = models.DateField(null=True, blank=True)  # null: the document gave none (Unknown)
    opening_balance = money(null=True, blank=True)
    purchases = money(null=True, blank=True)
    emis_billed = money(null=True, blank=True)
    interest = money(null=True, blank=True)
    fees = money(null=True, blank=True)
    taxes = money(null=True, blank=True)
    payments_credits = money(null=True, blank=True)
    new_emi_conversions = money(null=True, blank=True)
    total_due = money()
    minimum_due = money(null=True, blank=True)
    source = models.CharField(max_length=8, choices=Source.choices)
    document_id = models.UUIDField(null=True, blank=True)
    source_ref = models.TextField(null=True, blank=True)
    f02_statement_id = models.UUIDField(null=True, blank=True)
    identity_result = models.CharField(max_length=12, choices=Identity.choices)
    superseded_by = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="supersedes"
    )
    fact_status = models.CharField(max_length=8, choices=Fact.choices)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "card_statement"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "profile", "statement_date"],
                condition=Q(superseded_by__isnull=True),
                name="card_statement_date_current",
            ),
            models.CheckConstraint(
                condition=Q(due_date__gte=F("statement_date")), name="card_statement_due_after"
            ),
            models.CheckConstraint(
                condition=Q(minimum_due__gte=0), name="card_statement_minimum_not_negative"
            ),
        ]


class CardStatementPoints(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    statement = models.OneToOneField(CardStatement, on_delete=models.PROTECT)
    opening = models.BigIntegerField(null=True, blank=True)
    earned = models.BigIntegerField(null=True, blank=True)
    redeemed = models.BigIntegerField(null=True, blank=True)
    expired = models.BigIntegerField(null=True, blank=True)
    closing = models.BigIntegerField(null=True, blank=True)
    expiring_soon_points = models.BigIntegerField(null=True, blank=True)
    expiring_on = models.DateField(null=True, blank=True)
    chain_ok = models.BooleanField(default=True)
    continues_previous = models.BooleanField(null=True, blank=True)

    class Meta:
        db_table = "card_statement_points"


class SummaryMismatch(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    statement = models.ForeignKey(
        CardStatement, on_delete=models.PROTECT, related_name="mismatches"
    )
    kind = models.CharField(max_length=20)
    summary_amount = money()
    lines_amount = money()
    resolved_by_id = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "card_summary_mismatch"


class EmiPlan(TenantOwnedModel):
    class Origin(models.TextChoices):
        OWNER = "owner"
        STATEMENT = "statement"

    class State(models.TextChoices):
        ACTIVE = "active"
        PRE_CLOSED = "pre_closed"
        COMPLETED = "completed"

    class Fact(models.TextChoices):
        VERIFIED = "verified"
        DERIVED = "derived"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    profile = models.ForeignKey(CardProfile, on_delete=models.PROTECT, related_name="emi_plans")
    source_entry_id = models.UUIDField(null=True, blank=True)
    principal = money()
    annual_rate = rate(null=True, blank=True)
    tenure_months = models.SmallIntegerField(null=True, blank=True)
    instalment_amount = money(null=True, blank=True)
    processing_fee = money(null=True, blank=True)
    start_date = models.DateField()
    origin = models.CharField(max_length=10, choices=Origin.choices)
    conversion_posted = models.BooleanField(default=False)
    state = models.CharField(max_length=10, choices=State.choices, default=State.ACTIVE)
    fact_status = models.CharField(max_length=8, choices=Fact.choices)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "card_emi_plan"
        constraints = [
            models.CheckConstraint(condition=Q(principal__gt=0), name="card_emi_principal_positive")
        ]


class EmiInstalment(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    plan = models.ForeignKey(EmiPlan, on_delete=models.PROTECT, related_name="instalments")
    statement = models.ForeignKey(CardStatement, on_delete=models.PROTECT, related_name="+")
    sequence = models.SmallIntegerField()
    principal_part = money()
    interest_part = money()
    tax_part = money()
    issuer_remaining_principal = money(null=True, blank=True)
    principal_entry_id = models.UUIDField(null=True, blank=True)
    interest_entry_id = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "card_emi_instalment"
        constraints = [
            models.UniqueConstraint(fields=["tenant_id", "plan", "sequence"], name="card_emi_seq")
        ]


class EmiPrincipalMismatch(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    plan = models.ForeignKey(EmiPlan, on_delete=models.PROTECT, related_name="mismatches")
    instalment = models.ForeignKey(EmiInstalment, on_delete=models.PROTECT, related_name="+")
    computed_remaining = money()
    issuer_remaining = money()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "card_emi_mismatch"


class CardLineClassification(TenantOwnedModel):
    class Confidence(models.TextChoices):
        HIGH = "high"
        MEDIUM = "medium"
        LOW = "low"
        OWNER = "owner"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    entry_id = models.UUIDField()
    profile = models.ForeignKey(CardProfile, on_delete=models.PROTECT, related_name="+")
    charge_type = models.CharField(max_length=40)
    rule_id = models.TextField(null=True, blank=True)
    confidence = models.CharField(max_length=8, choices=Confidence.choices)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "card_line_classification"
        indexes = [models.Index(fields=["tenant_id", "entry_id"], name="card_classif_entry")]


class CardDispute(TenantOwnedModel):
    class State(models.TextChoices):
        OPEN = "open"
        REVERSED = "reversed"
        REJECTED = "rejected"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    profile = models.ForeignKey(CardProfile, on_delete=models.PROTECT, related_name="disputes")
    entry_id = models.UUIDField()
    state = models.CharField(max_length=10, choices=State.choices, default=State.OPEN)
    reversal_entry_id = models.UUIDField(null=True, blank=True)
    note = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "card_dispute"


class CardOutsidePayment(TenantOwnedModel):
    class Treatment(models.TextChoices):
        GIFT = "gift"
        LOAN = "loan"
        OTHER = "other"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    profile = models.ForeignKey(CardProfile, on_delete=models.PROTECT, related_name="+")
    entry_id = models.UUIDField()
    payer_person_id = models.UUIDField(null=True, blank=True)
    payer_name = models.TextField(null=True, blank=True)
    treatment = models.CharField(max_length=6, choices=Treatment.choices)
    confirmed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "card_outside_payment"
        constraints = [
            models.CheckConstraint(
                condition=Q(payer_person_id__isnull=False) | Q(payer_name__isnull=False),
                name="card_outside_payer_set",
            )
        ]


class CardSettings(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    utilisation_threshold = models.DecimalField(max_digits=9, decimal_places=6, default=30)
    default_gst_rate = rate(default=18)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "card_settings"
