"""Loan tables (data-model.md). Nothing here stores an outstanding balance, a schedule, an accrued
interest figure, an available limit, a loan-to-value or an EMI status: those are computed on read.
Stored amounts are facts copied from a document, terms the owner records, or point-in-time
evidence. The loan number is the F02 account's number (encrypted there); it is not repeated here.
"""

from __future__ import annotations

from typing import Any

from django.db import models
from django.db.models import F, Q

from pfm.common.ids import uuid7
from pfm.common.tenancy import TenantOwnedModel


def money(**options: Any) -> models.DecimalField[Any, Any]:
    return models.DecimalField(max_digits=19, decimal_places=4, **options)


def pct(**options: Any) -> models.DecimalField[Any, Any]:
    return models.DecimalField(max_digits=9, decimal_places=6, **options)


class Base(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        abstract = True


class Loan(Base):
    class Kind(models.TextChoices):
        HOME = "home"
        PERSONAL = "personal"
        GOLD = "gold"
        VEHICLE = "vehicle"
        EDUCATION = "education"
        LAP = "loan_against_property"
        CREDIT_LINE = "credit_line"
        PRIVATE_TAKEN = "private_taken"
        PRIVATE_GIVEN = "private_given"

    class Pattern(models.TextChoices):
        EMI = "emi"
        BULLET = "interest_only_bullet"
        DRAWDOWN = "drawdown"
        NONE = "no_fixed_schedule"

    class Lifecycle(models.TextChoices):
        ACTIVE = "active"
        CLOSED = "closed"
        REFINANCED = "refinanced"

    financial_account_id = models.UUIDField()
    kind = models.CharField(max_length=24, choices=Kind.choices)
    purpose = models.CharField(max_length=16, null=True, blank=True)
    lender_institution_code = models.TextField(null=True, blank=True)
    lender_person_id = models.UUIDField(null=True, blank=True)
    sanctioned_amount = money(null=True, blank=True)
    start_date = models.DateField(null=True, blank=True)
    repayment_pattern = models.CharField(max_length=24, choices=Pattern.choices, default="emi")
    emi_day = models.SmallIntegerField(null=True, blank=True)
    repaying_financial_account_id = models.UUIDField(null=True, blank=True)
    interest_method = models.CharField(max_length=20, default="monthly_reducing")
    emi_rounding = models.CharField(max_length=8, default="nearest")
    maturity_date = models.DateField(null=True, blank=True)
    bullet_amount = money(null=True, blank=True)
    credit_limit = money(null=True, blank=True)
    limit_valid_to = models.DateField(null=True, blank=True)
    prepayment_charge_rule = models.JSONField(default=dict)
    foreclosure_charge_rule = models.JSONField(default=dict)
    ltv_max_percent = pct(null=True, blank=True)
    ltv_warning_percent = pct(null=True, blank=True)
    predecessor_loan_id = models.UUIDField(null=True, blank=True)
    recurring_item_id = models.UUIDField(null=True, blank=True)
    lifecycle = models.CharField(max_length=10, choices=Lifecycle.choices, default="active")
    closed_on = models.DateField(null=True, blank=True)

    class Meta:
        db_table = "loan"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "financial_account_id"], name="loan_account"
            ),
            models.CheckConstraint(
                condition=Q(emi_day__isnull=True) | (Q(emi_day__gte=1) & Q(emi_day__lte=31)),
                name="loan_emi_day_range",
            ),
        ]


class LoanTermVersion(Base):
    class Change(models.TextChoices):
        INITIAL = "initial"
        RATE_EMI_KEPT = "rate_changed_emi_kept"
        RATE_TENURE_KEPT = "rate_changed_tenure_kept"
        MORATORIUM = "moratorium"
        EMI_CHANGED = "emi_changed"
        PART_PAYMENT = "part_payment_effect"
        OTHER = "other"

    loan = models.ForeignKey(Loan, on_delete=models.PROTECT, related_name="terms")
    effective_from = models.DateField()
    rate_kind = models.CharField(max_length=8, default="fixed")
    fixed_rate = pct(null=True, blank=True)
    benchmark_name = models.TextField(null=True, blank=True)
    benchmark_value = pct(null=True, blank=True)
    spread = pct(null=True, blank=True)
    effective_rate = pct(null=True, blank=True)
    emi_amount = money(null=True, blank=True)
    tenure_months_remaining = models.IntegerField(null=True, blank=True)
    change_kind = models.CharField(max_length=24, choices=Change.choices, default="initial")
    moratorium_until = models.DateField(null=True, blank=True)
    supersedes = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="superseded_by"
    )
    note = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "loan_term_version"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "loan", "effective_from"],
                condition=Q(supersedes__isnull=True),
                name="loan_term_day",
            )
        ]


class Disbursal(Base):
    class Recipient(models.TextChoices):
        OWN = "own_account"
        PARTY = "party"
        REFINANCE = "refinance"

    loan = models.ForeignKey(Loan, on_delete=models.PROTECT, related_name="disbursals")
    disbursal_date = models.DateField()
    amount = money()
    recipient_kind = models.CharField(max_length=12, choices=Recipient.choices)
    recipient_financial_account_id = models.UUIDField(null=True, blank=True)
    recipient_person_id = models.UUIDField(null=True, blank=True)
    closes_loan_id = models.UUIDField(null=True, blank=True)
    entry_id = models.UUIDField()
    soa_row_id = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "loan_disbursal"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "loan", "entry_id"], name="disbursal_entry"
            ),
            models.CheckConstraint(condition=Q(amount__gt=0), name="disbursal_positive"),
        ]


class Repayment(Base):
    """Append-only. A verified or corrected split is a new row that supersedes the old one."""

    class Kind(models.TextChoices):
        EMI = "emi"
        INTEREST_ONLY = "interest_only"
        PART_PAYMENT = "part_payment"
        FORECLOSURE = "foreclosure"
        DRAWDOWN_REPAYMENT = "drawdown_repayment"
        PRIVATE_REPAYMENT = "private_repayment"
        CAPITALISATION = "capitalisation"

    loan = models.ForeignKey(Loan, on_delete=models.PROTECT, related_name="repayments")
    entry_id = models.UUIDField()
    paid_on = models.DateField()
    kind = models.CharField(max_length=20, choices=Kind.choices)
    principal_amount = money()
    interest_amount = money()
    charges_amount = money()
    split_status = models.CharField(max_length=8, default="derived")
    payer_person_id = models.UUIDField(null=True, blank=True)
    payer_untracked = models.BooleanField(default=False)
    supersedes = models.OneToOneField(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="superseded_by"
    )
    expected_entry_id = models.UUIDField(null=True, blank=True)
    occurrence_date = models.DateField(null=True, blank=True)
    soa_row_id = models.UUIDField(null=True, blank=True)
    effect = models.CharField(max_length=14, null=True, blank=True)

    class Meta:
        db_table = "loan_repayment"
        constraints = [
            models.CheckConstraint(
                condition=Q(principal_amount__gte=0)
                & Q(interest_amount__gte=0)
                & Q(charges_amount__gte=0),
                name="repayment_parts",
            ),
        ]


class LoanCharge(Base):
    class Kind(models.TextChoices):
        PROCESSING_FEE = "processing_fee"
        BOUNCE = "bounce"
        PENAL = "penal_interest"
        LATE_FEE = "late_fee"
        PREPAYMENT = "prepayment"
        FORECLOSURE = "foreclosure"
        OTHER = "other"

    loan = models.ForeignKey(Loan, on_delete=models.PROTECT, related_name="charges")
    kind = models.CharField(max_length=16, choices=Kind.choices)
    charged_on = models.DateField()
    amount = money()
    tax_amount = money(default=0)
    entry_id = models.UUIDField()
    repayment = models.ForeignKey(
        Repayment, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    soa_row_id = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "loan_charge"
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0) & Q(tax_amount__gte=0), name="charge_amounts"
            )
        ]


class LoanLink(Base):
    class Kind(models.TextChoices):
        REFINANCE = "refinance"
        BALANCE_TRANSFER = "balance_transfer"
        RENEWAL = "renewal"
        TOP_UP = "top_up"

    old_loan = models.ForeignKey(Loan, on_delete=models.PROTECT, related_name="links_out")
    new_loan = models.ForeignKey(Loan, on_delete=models.PROTECT, related_name="links_in")
    kind = models.CharField(max_length=16, choices=Kind.choices)
    linked_on = models.DateField()
    disbursal = models.ForeignKey(
        Disbursal, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    unlinks = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )

    class Meta:
        db_table = "loan_link"
        constraints = [
            models.CheckConstraint(condition=~Q(old_loan=F("new_loan")), name="link_two_loans")
        ]


class Pledge(Base):
    loan = models.ForeignKey(Loan, on_delete=models.PROTECT, related_name="pledges")
    description = models.TextField()
    weight_grams = models.DecimalField(max_digits=12, decimal_places=3)
    purity_karat = models.SmallIntegerField(null=True, blank=True)
    purity_fineness = models.SmallIntegerField(null=True, blank=True)
    pledge_ref = models.TextField(null=True, blank=True)
    receipt_document_id = models.UUIDField(null=True, blank=True)
    state = models.CharField(max_length=8, default="active")
    pledged_on = models.DateField()
    released_on = models.DateField(null=True, blank=True)

    class Meta:
        db_table = "loan_pledge"
        constraints = [
            models.CheckConstraint(condition=Q(weight_grams__gt=0), name="pledge_weight"),
            models.CheckConstraint(
                condition=(
                    Q(purity_karat__gte=8, purity_karat__lte=24, purity_fineness__isnull=True)
                )
                | (Q(purity_fineness__gte=1, purity_fineness__lte=999, purity_karat__isnull=True)),
                name="pledge_purity_one_of",
            ),
        ]


class PledgeHistory(Base):
    pledge = models.ForeignKey(Pledge, on_delete=models.PROTECT, related_name="history")
    loan = models.ForeignKey(Loan, on_delete=models.PROTECT, related_name="+")
    from_date = models.DateField()
    to_date = models.DateField(null=True, blank=True)

    class Meta:
        db_table = "loan_pledge_history"


class LoanAlertState(Base):
    loan = models.ForeignKey(Loan, on_delete=models.PROTECT, related_name="alert_states")
    kind = models.CharField(max_length=20)
    armed = models.BooleanField(default=True)
    last_ratio = pct(null=True, blank=True)
    last_alerted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "loan_alert_state"
        constraints = [
            models.UniqueConstraint(fields=["tenant_id", "loan", "kind"], name="alert_state_kind")
        ]


class PrivateLoanTerms(Base):
    loan = models.OneToOneField(Loan, on_delete=models.PROTECT, related_name="private_terms")
    interest_rate = pct(null=True, blank=True)
    interest_kind = models.CharField(max_length=8, null=True, blank=True)
    interest_due = models.CharField(max_length=10, null=True, blank=True)
    commitment_kind = models.CharField(max_length=16, null=True, blank=True)
    commitment_text = models.TextField(null=True, blank=True)
    target_date = models.DateField(null=True, blank=True)
    instalment_amount = money(null=True, blank=True)
    instalment_frequency = models.CharField(max_length=10, null=True, blank=True)
    reminder_lead_days = models.IntegerField(null=True, blank=True)

    class Meta:
        db_table = "loan_private_terms"


class LoanSoa(Base):
    class State(models.TextChoices):
        IMPORTED = "imported"
        RECONCILING = "reconciling"
        RECONCILED = "reconciled"
        BROKEN = "broken"
        SUPERSEDED = "superseded"

    loan = models.ForeignKey(Loan, on_delete=models.PROTECT, related_name="soas")
    document_id = models.UUIDField(null=True, blank=True)
    source = models.CharField(max_length=14)
    reader_ref = models.TextField(null=True, blank=True)
    reader_version = models.TextField(null=True, blank=True)
    period_start = models.DateField()
    period_end = models.DateField()
    opening_principal = money()
    closing_principal = money()
    gate_result = models.CharField(max_length=8, default="passed")
    state = models.CharField(max_length=12, choices=State.choices, default="imported")
    reconciled_at = models.DateTimeField(null=True, blank=True)
    broken_reason = models.TextField(null=True, blank=True)
    platform_closing_at_import = money(null=True, blank=True)
    implied_rate = pct(null=True, blank=True)
    rate_change_flag = models.BooleanField(default=False)

    class Meta:
        db_table = "loan_soa"
        constraints = [
            models.CheckConstraint(
                condition=Q(period_end__gte=F("period_start")), name="soa_period"
            )
        ]


class LoanSoaRow(Base):
    soa = models.ForeignKey(LoanSoa, on_delete=models.PROTECT, related_name="rows")
    row_no = models.IntegerField()
    row_date = models.DateField()
    row_kind = models.CharField(max_length=14)
    principal = money(default=0)
    interest = money(default=0)
    charges = money(default=0)
    tax = money(default=0)
    total = money(default=0)
    reference = models.TextField(null=True, blank=True)
    page_ref = models.TextField(null=True, blank=True)
    document_locator = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "loan_soa_row"
        constraints = [
            models.UniqueConstraint(fields=["tenant_id", "soa", "row_no"], name="soa_row_no")
        ]


class SoaMatch(Base):
    soa_row = models.ForeignKey(LoanSoaRow, on_delete=models.PROTECT, related_name="matches")
    entry_id = models.UUIDField(null=True, blank=True)
    state = models.CharField(max_length=14, default="proposed")
    reasons = models.JSONField(default=list)
    platform_principal = money(null=True, blank=True)
    platform_interest = money(null=True, blank=True)
    platform_charges = money(null=True, blank=True)
    difference_kind = models.CharField(max_length=14, null=True, blank=True)
    resolution_entry_id = models.UUIDField(null=True, blank=True)
    decided_by = models.CharField(max_length=64, null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "loan_soa_match"


class LenderScheduleRow(Base):
    loan = models.ForeignKey(Loan, on_delete=models.PROTECT, related_name="lender_rows")
    document_id = models.UUIDField(null=True, blank=True)
    due_date = models.DateField()
    emi = money()
    principal = money(null=True, blank=True)
    interest = money(null=True, blank=True)
    closing = money(null=True, blank=True)
    superseded_by_id = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "loan_lender_schedule_row"


class InterestCertificate(Base):
    loan = models.ForeignKey(Loan, on_delete=models.PROTECT, related_name="certificates")
    financial_year = models.CharField(max_length=7)
    interest_amount = money()
    principal_amount = money(null=True, blank=True)
    document_id = models.UUIDField(null=True, blank=True)
    difference_interest = money(null=True, blank=True)
    flagged = models.BooleanField(default=False)

    class Meta:
        db_table = "loan_interest_certificate"


class LoanSettings(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    soa_match_window_days = models.IntegerField(default=3)
    rate_change_tolerance_pp = models.DecimalField(max_digits=9, decimal_places=6, default="0.05")
    ltv_warning_default_percent = models.DecimalField(max_digits=9, decimal_places=6, default=70)
    default_interest_method = models.CharField(max_length=20, default="monthly_reducing")
    default_emi_rounding = models.CharField(max_length=8, default="nearest")
    reminder_lead_days_instalment = models.IntegerField(default=7)
    reminder_lead_days_target = models.IntegerField(default=30)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "loan_settings"
