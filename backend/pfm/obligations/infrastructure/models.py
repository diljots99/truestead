"""Obligation tables (data-model.md). Nothing here stores a balance or a "paid" flag: paid, partly
paid, overdue and paid in advance are computed from active matches, coverage and the date (R4).
Unknown amounts are NULL, never zero. Cross-module ids are plain UUIDs."""

from __future__ import annotations

from typing import Any

from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.db.models import Q

from pfm.common.ids import uuid7
from pfm.common.tenancy import TenantOwnedModel


def money(**options: Any) -> models.DecimalField[Any, Any]:
    return models.DecimalField(max_digits=19, decimal_places=4, **options)


def new_id() -> models.UUIDField[Any, Any]:
    return models.UUIDField(primary_key=True, default=uuid7, editable=False)


def default_offsets() -> list[int]:
    return [7, 2, 0]


def default_overdue() -> list[int]:
    return [1]


class Obligation(TenantOwnedModel):
    id = new_id()
    kind = models.CharField(max_length=20)
    payee_label = models.TextField()
    payee_counterparty = models.TextField(null=True, blank=True)
    category_id = models.UUIDField(null=True, blank=True)
    source = models.CharField(max_length=24, default="manual")
    source_ref = models.UUIDField(null=True, blank=True)
    owner_module = models.CharField(max_length=20, null=True, blank=True)
    linked_type = models.CharField(max_length=20, null=True, blank=True)
    linked_id = models.UUIDField(null=True, blank=True)
    property_label = models.TextField(null=True, blank=True)
    watched_sender = models.TextField(null=True, blank=True)
    consumer_ref_index = models.BinaryField(null=True, blank=True)
    notify_owner_when_overdue = models.BooleanField(default=True)
    state = models.CharField(max_length=10, default="active")
    ended_on = models.DateField(null=True, blank=True)
    merged_into = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "ob_obligation"
        indexes = [models.Index(fields=["tenant_id", "state"], name="ob_obligation_state")]


class ObligationTerms(TenantOwnedModel):
    id = new_id()
    obligation = models.ForeignKey(Obligation, on_delete=models.PROTECT, related_name="terms")
    effective_from = models.DateField()
    amount = money(null=True, blank=True)
    estimate = money(null=True, blank=True)
    currency = models.CharField(max_length=3, default="INR")
    schedule_kind = models.CharField(max_length=16)
    interval_n = models.SmallIntegerField(null=True, blank=True)
    anchor_date = models.DateField()
    paying_account_id = models.UUIDField(null=True, blank=True)
    payment_method = models.CharField(max_length=12, default="manual")
    responsible_person_id = models.UUIDField()
    reminder_offsets = ArrayField(models.SmallIntegerField(), null=True, blank=True)
    amount_is_fixed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "ob_obligation_terms"
        indexes = [
            models.Index(fields=["tenant_id", "obligation", "effective_from"], name="ob_terms_eff")
        ]


class Occurrence(TenantOwnedModel):
    id = new_id()
    obligation = models.ForeignKey(Obligation, on_delete=models.PROTECT, related_name="occurrences")
    due_date = models.DateField()
    period_start = models.DateField(null=True, blank=True)
    period_end = models.DateField(null=True, blank=True)
    amount = money(null=True, blank=True)
    amount_basis = models.CharField(max_length=10, default="expected")
    state = models.CharField(max_length=10, default="expected")
    waive_reason = models.TextField(null=True, blank=True)
    amount_after_due = money(null=True, blank=True)
    owner_paid_amount = money(null=True, blank=True)  # status pushed by the owning feature (FR-007)
    terms = models.ForeignKey(ObligationTerms, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "ob_occurrence"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "obligation", "due_date"], name="ob_occurrence_due"
            ),
            models.CheckConstraint(
                condition=~Q(state__in=["waived", "cancelled"]) | Q(waive_reason__isnull=False),
                name="ob_occurrence_reason",
            ),
        ]
        indexes = [models.Index(fields=["tenant_id", "due_date"], name="ob_occurrence_date")]


class OccurrenceEvent(TenantOwnedModel):
    id = new_id()
    occurrence = models.ForeignKey(Occurrence, on_delete=models.PROTECT, related_name="events")
    event = models.CharField(max_length=20)
    detail = models.JSONField(default=dict)
    at = models.DateTimeField()
    by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "ob_occurrence_event"


class Bill(TenantOwnedModel):
    id = new_id()
    occurrence = models.OneToOneField(Occurrence, on_delete=models.PROTECT, related_name="bill")
    document_id = models.UUIDField(null=True, blank=True)
    reader_id = models.TextField(null=True, blank=True)
    reader_version = models.TextField(null=True, blank=True)
    origin = models.CharField(max_length=14, default="manual")
    bill_number = models.TextField(null=True, blank=True)
    consumer_number_enc = models.BinaryField(null=True, blank=True)
    consumer_number_index = models.BinaryField(null=True, blank=True)
    period_start = models.DateField(null=True, blank=True)
    period_end = models.DateField(null=True, blank=True)
    units_used = money(null=True, blank=True)
    reading_previous = money(null=True, blank=True)
    reading_current = money(null=True, blank=True)
    previous_balance = money(null=True, blank=True)
    current_charges = money(null=True, blank=True)
    taxes = money(null=True, blank=True)
    rebates = money(null=True, blank=True)
    late_fees = money(null=True, blank=True)
    amount_due = money()
    due_date = models.DateField()
    amount_after_due = money(null=True, blank=True)
    extras = models.JSONField(default=dict)
    status = models.CharField(max_length=14, default="read")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "ob_bill"


class BillComponent(TenantOwnedModel):
    id = new_id()
    bill = models.ForeignKey(Bill, on_delete=models.CASCADE, related_name="components")
    label = models.TextField()
    amount = money()
    kind = models.CharField(max_length=8)
    position = models.SmallIntegerField(default=0)

    class Meta:
        db_table = "ob_bill_component"


class ObligationMatch(TenantOwnedModel):
    id = new_id()
    occurrence = models.ForeignKey(Occurrence, on_delete=models.PROTECT, related_name="matches")
    entry_id = models.UUIDField()
    line_id = models.UUIDField()
    amount = money()
    currency = models.CharField(max_length=3, default="INR")
    how = models.CharField(max_length=20)
    reasons = models.JSONField(default=list)
    state = models.CharField(max_length=8, default="active")
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "ob_match"
        constraints = [models.CheckConstraint(condition=Q(amount__gt=0), name="ob_match_positive")]
        indexes = [models.Index(fields=["tenant_id", "line_id"], name="ob_match_line")]


class MatchEvent(TenantOwnedModel):
    id = new_id()
    match = models.ForeignKey(ObligationMatch, on_delete=models.PROTECT, related_name="events")
    event = models.CharField(max_length=10)
    cause = models.CharField(max_length=20)
    at = models.DateTimeField()
    by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "ob_match_event"


class MatchProposal(TenantOwnedModel):
    id = new_id()
    occurrence = models.ForeignKey(Occurrence, on_delete=models.CASCADE, related_name="proposals")
    entry_id = models.UUIDField()
    line_id = models.UUIDField()
    proposed_amount = money()
    score = models.DecimalField(max_digits=6, decimal_places=3, default=0)
    reasons = models.JSONField(default=list)
    ambiguity_group = models.UUIDField(null=True, blank=True)
    state = models.CharField(max_length=10, default="open")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "ob_match_proposal"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "occurrence", "line_id"],
                condition=Q(state="open"),
                name="ob_proposal_open_unique",
            )
        ]


class PaymentCredit(TenantOwnedModel):
    id = new_id()
    obligation = models.ForeignKey(Obligation, on_delete=models.PROTECT, related_name="credits")
    source_match = models.ForeignKey(ObligationMatch, on_delete=models.PROTECT, related_name="+")
    amount = money()
    state = models.CharField(max_length=10, default="open")
    assigned_to_occurrence = models.ForeignKey(
        Occurrence, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "ob_payment_credit"


class AdvanceCoverage(TenantOwnedModel):
    id = new_id()
    obligation = models.ForeignKey(Obligation, on_delete=models.PROTECT, related_name="coverages")
    match = models.ForeignKey(ObligationMatch, on_delete=models.PROTECT, related_name="+")
    total_paid = money()
    periods_covered = models.SmallIntegerField()
    offer_text = models.TextField(null=True, blank=True)
    offer_paid_periods = models.SmallIntegerField(null=True, blank=True)
    offer_free_periods = models.SmallIntegerField(null=True, blank=True)
    effective_per_period = money()
    state = models.CharField(max_length=8, default="active")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "ob_advance_coverage"
        constraints = [
            models.CheckConstraint(condition=Q(periods_covered__gte=2), name="ob_cov_periods")
        ]


class AdvanceCoverageItem(TenantOwnedModel):
    id = new_id()
    coverage = models.ForeignKey(AdvanceCoverage, on_delete=models.CASCADE, related_name="items")
    occurrence = models.ForeignKey(
        Occurrence, on_delete=models.PROTECT, related_name="coverage_items"
    )
    allocated_amount = money()
    is_free_period = models.BooleanField(default=False)
    active = models.BooleanField(default=True)

    class Meta:
        db_table = "ob_advance_coverage_item"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "occurrence"],
                condition=Q(active=True),
                name="ob_cov_item_active_unique",
            )
        ]


class Mandate(TenantOwnedModel):
    id = new_id()
    obligation = models.ForeignKey(Obligation, on_delete=models.PROTECT, related_name="mandates")
    type = models.CharField(max_length=12)
    payee_label = models.TextField(null=True, blank=True)
    paying_account_id = models.UUIDField()
    max_amount = money(null=True, blank=True)
    frequency = models.CharField(max_length=16)
    reference_enc = models.BinaryField(null=True, blank=True)
    state = models.CharField(max_length=8, default="active")
    started_on = models.DateField()
    ended_on = models.DateField(null=True, blank=True)

    class Meta:
        db_table = "ob_mandate"


class Subscription(TenantOwnedModel):
    id = new_id()
    obligation = models.OneToOneField(
        Obligation, on_delete=models.PROTECT, related_name="subscription"
    )
    provider = models.TextField()
    plan = models.TextField(null=True, blank=True)
    status = models.CharField(max_length=10, default="active")
    started_on = models.DateField(null=True, blank=True)
    trial_ends_on = models.DateField(null=True, blank=True)
    cancelled_on = models.DateField(null=True, blank=True)
    payment_method_label = models.TextField(null=True, blank=True)
    proposal_ref = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "ob_subscription"
        constraints = [
            models.CheckConstraint(
                condition=~Q(status="cancelled") | Q(cancelled_on__isnull=False),
                name="ob_subscription_cancel_date",
            )
        ]


class SubscriptionPriceVersion(TenantOwnedModel):
    id = new_id()
    subscription = models.ForeignKey(Subscription, on_delete=models.PROTECT, related_name="prices")
    effective_from = models.DateField()
    price = money()
    currency = models.CharField(max_length=3, default="INR")
    source = models.CharField(max_length=16, default="owner")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "ob_subscription_price"


class SubscriptionAlertState(TenantOwnedModel):
    id = new_id()
    subscription = models.ForeignKey(Subscription, on_delete=models.PROTECT, related_name="alerts")
    kind = models.CharField(max_length=24)
    occurrence = models.ForeignKey(
        Occurrence, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    detail = models.JSONField(default=dict)
    state = models.CharField(max_length=12, default="open")
    owner_answer = models.CharField(max_length=12, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "ob_subscription_alert"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "subscription", "kind", "occurrence"],
                condition=Q(state="open"),
                name="ob_sub_alert_open",
            )
        ]


class ReminderRule(TenantOwnedModel):
    id = new_id()
    scope = models.CharField(max_length=10)
    scope_ref = models.TextField(null=True, blank=True)
    offsets_before = ArrayField(models.SmallIntegerField(), default=default_offsets)
    overdue_offsets_after = ArrayField(models.SmallIntegerField(), default=default_overdue)
    annual_renewal_days = models.SmallIntegerField(null=True, blank=True)
    trial_days = models.SmallIntegerField(null=True, blank=True)

    class Meta:
        db_table = "ob_reminder_rule"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "scope", "scope_ref"],
                name="ob_rule_scope",
                nulls_distinct=False,
            )
        ]


class HouseholdObligationSettings(TenantOwnedModel):
    id = new_id()
    auto_match_mode = models.CharField(max_length=20, default="auto_fixed_single")

    class Meta:
        db_table = "ob_settings"
        constraints = [models.UniqueConstraint(fields=["tenant_id"], name="ob_settings_tenant")]


class DuplicateCandidate(TenantOwnedModel):
    id = new_id()
    obligation_a = models.ForeignKey(Obligation, on_delete=models.PROTECT, related_name="+")
    obligation_b = models.ForeignKey(Obligation, on_delete=models.PROTECT, related_name="+")
    score = models.DecimalField(max_digits=6, decimal_places=3, default=0)
    reasons = models.JSONField(default=list)
    state = models.CharField(max_length=10, default="open")

    class Meta:
        db_table = "ob_duplicate_candidate"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "obligation_a", "obligation_b"], name="ob_duplicate_pair"
            )
        ]


class PendingChange(TenantOwnedModel):
    id = new_id()
    kind = models.CharField(max_length=20)
    payload = models.JSONField()
    proposed_by = models.CharField(max_length=64)
    state = models.CharField(max_length=10, default="pending")
    confirmed_by = models.CharField(max_length=64, null=True, blank=True)
    result_ref = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "ob_pending_change"
