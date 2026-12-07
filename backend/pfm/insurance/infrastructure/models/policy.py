"""Policy tables (data-model.md). Status, waiting-period ends and remaining cover are derived."""

from __future__ import annotations

from django.db import models
from django.db.models import F, Q

from pfm.insurance.domain.types import POLICY_TYPES, PROVIDER_KINDS, SAVINGS_TYPES
from pfm.insurance.infrastructure.models.base import MONEY, PERCENT, InsuranceModel


class Policy(InsuranceModel):
    predecessor = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT)
    policy_type = models.CharField(max_length=24)
    treatment = models.CharField(max_length=12)
    provider_kind = models.CharField(max_length=12, default="self_paid")
    condition_text = models.TextField(null=True, blank=True)
    insurer_name = models.CharField(max_length=200)
    plan_name = models.CharField(max_length=200, null=True, blank=True)
    number_ciphertext = models.BinaryField(null=True, blank=True)
    number_last4 = models.CharField(max_length=4, null=True, blank=True)
    number_index = models.BinaryField(null=True, blank=True)
    proposer_person_id = models.UUIDField()
    original_start_date = models.DateField()
    term_start_date = models.DateField(null=True, blank=True)
    term_end_date = models.DateField(null=True, blank=True)
    renewal_date = models.DateField(null=True, blank=True)
    policy_term_years = models.IntegerField(null=True, blank=True)
    premium_paying_term_years = models.IntegerField(null=True, blank=True)
    sum_assured = models.DecimalField(null=True, blank=True, **MONEY)
    deductible = models.DecimalField(null=True, blank=True, **MONEY)
    co_pay_percent = models.DecimalField(null=True, blank=True, **PERCENT)
    room_rent_limit_text = models.TextField(null=True, blank=True)
    no_claim_bonus_percent = models.DecimalField(null=True, blank=True, **PERCENT)
    no_claim_bonus_amount = models.DecimalField(null=True, blank=True, **MONEY)
    exclusions_text = models.TextField(null=True, blank=True)
    grace_period_days = models.IntegerField(null=True, blank=True)
    illustrated_maturity_amount = models.DecimalField(null=True, blank=True, **MONEY)
    illustrated_maturity_date = models.DateField(null=True, blank=True)
    ledger_account_id = models.UUIDField(null=True, blank=True)
    notes = models.TextField(null=True, blank=True)
    fact_status = models.CharField(max_length=12, default="Confirmed")
    void_reason = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "insurance_policy"
        base_manager_name = "unscoped"
        indexes = [models.Index(fields=["tenant_id", "renewal_date"], name="ins_pol_renewal")]
        constraints = [
            models.CheckConstraint(
                condition=Q(policy_type__in=list(POLICY_TYPES)), name="ins_pol_type"
            ),
            models.CheckConstraint(
                condition=Q(treatment__in=["protection", "savings"]), name="ins_pol_treatment"
            ),
            models.CheckConstraint(
                condition=(Q(treatment="savings") & Q(policy_type__in=sorted(SAVINGS_TYPES)))
                | (Q(treatment="protection") & ~Q(policy_type__in=sorted(SAVINGS_TYPES))),
                name="ins_pol_treatment_matches_type",
            ),
            models.CheckConstraint(
                condition=Q(provider_kind__in=list(PROVIDER_KINDS)), name="ins_pol_provider"
            ),
            models.CheckConstraint(
                condition=Q(provider_kind="self_paid")
                | (Q(condition_text__isnull=False) & ~Q(condition_text="")),
                name="ins_pol_condition",
            ),
            models.CheckConstraint(
                condition=Q(term_start_date__isnull=True)
                | Q(term_end_date__isnull=True)
                | Q(term_end_date__gte=F("term_start_date")),
                name="ins_pol_term_order",
            ),
            models.CheckConstraint(
                condition=Q(sum_assured__isnull=True) | Q(sum_assured__gte=0), name="ins_pol_sum"
            ),
            models.CheckConstraint(
                condition=~Q(treatment="savings") | Q(ledger_account_id__isnull=False),
                name="ins_pol_savings_account",
            ),
            models.CheckConstraint(
                condition=Q(fact_status__in=["Confirmed", "Inferred", "Derived"]),
                name="ins_pol_fact_status",
            ),
            models.UniqueConstraint(
                fields=["tenant_id", "number_index", "term_start_date"],
                condition=Q(number_index__isnull=False, term_start_date__isnull=False),
                name="ins_pol_number_term",
            ),
        ]


class PolicyInsured(InsuranceModel):
    policy = models.ForeignKey(Policy, on_delete=models.PROTECT, related_name="insured")
    person_id = models.UUIDField()
    role = models.CharField(max_length=16)
    continuity_date = models.DateField(null=True, blank=True)
    relationship_to_proposer = models.CharField(max_length=60, default="")

    class Meta:
        db_table = "insurance_policy_insured"
        base_manager_name = "unscoped"
        constraints = [
            models.UniqueConstraint(fields=["policy", "person_id"], name="ins_insured_once"),
            models.CheckConstraint(
                condition=Q(role__in=["life_insured", "insured_member", "owner_of_asset"]),
                name="ins_insured_role",
            ),
        ]


class PolicyNominee(InsuranceModel):
    policy = models.ForeignKey(Policy, on_delete=models.PROTECT, related_name="nominees")
    person_id = models.UUIDField(null=True, blank=True)
    display_name = models.CharField(max_length=200)
    relationship = models.CharField(max_length=60, default="")
    share_percent = models.DecimalField(**PERCENT)
    identifier_ciphertext = models.BinaryField(null=True, blank=True)
    identifier_last4 = models.CharField(max_length=4, null=True, blank=True)
    identifier_index = models.BinaryField(null=True, blank=True)

    class Meta:
        db_table = "insurance_policy_nominee"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(
                condition=Q(share_percent__gt=0, share_percent__lte=100), name="ins_nominee_share"
            )
        ]


class PolicyRider(InsuranceModel):
    policy = models.ForeignKey(Policy, on_delete=models.PROTECT, related_name="riders")
    name = models.CharField(max_length=200)
    sum_assured = models.DecimalField(null=True, blank=True, **MONEY)
    premium = models.DecimalField(null=True, blank=True, **MONEY)
    notes = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "insurance_policy_rider"
        base_manager_name = "unscoped"


class PolicySubLimit(InsuranceModel):
    policy = models.ForeignKey(Policy, on_delete=models.PROTECT, related_name="sub_limits")
    label = models.CharField(max_length=200)
    amount = models.DecimalField(null=True, blank=True, **MONEY)
    percent = models.DecimalField(null=True, blank=True, **PERCENT)

    class Meta:
        db_table = "insurance_policy_sub_limit"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(
                condition=(Q(amount__isnull=False) & Q(percent__isnull=True))
                | (Q(amount__isnull=True) & Q(percent__isnull=False)),
                name="ins_sublimit_one",
            ),
            models.CheckConstraint(
                condition=Q(amount__isnull=True) | Q(amount__gte=0), name="ins_sublimit_amount"
            ),
            models.CheckConstraint(
                condition=Q(percent__isnull=True) | Q(percent__gte=0, percent__lte=100),
                name="ins_sublimit_percent",
            ),
        ]


class PolicyWaitingPeriod(InsuranceModel):
    policy = models.ForeignKey(Policy, on_delete=models.PROTECT, related_name="waiting_periods")
    person_id = models.UUIDField(null=True, blank=True)
    kind = models.CharField(max_length=20)
    label = models.CharField(max_length=200, null=True, blank=True)
    duration_value = models.IntegerField()
    duration_unit = models.CharField(max_length=8)

    class Meta:
        db_table = "insurance_policy_waiting_period"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(condition=Q(duration_value__gt=0), name="ins_wait_value"),
            models.CheckConstraint(
                condition=Q(duration_unit__in=["days", "months", "years"]), name="ins_wait_unit"
            ),
            models.CheckConstraint(
                condition=Q(
                    kind__in=["initial", "pre_existing", "specific_illness", "maternity", "other"]
                ),
                name="ins_wait_kind",
            ),
        ]


class PolicyAsset(InsuranceModel):
    policy = models.ForeignKey(Policy, on_delete=models.PROTECT, related_name="assets")
    asset_id = models.UUIDField(null=True, blank=True)
    asset_label = models.CharField(max_length=200, null=True, blank=True)

    class Meta:
        db_table = "insurance_policy_asset"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(
                condition=Q(asset_id__isnull=False) | Q(asset_label__isnull=False),
                name="ins_asset_ref",
            )
        ]


class PolicyEvent(InsuranceModel):
    """Append-only. Closing events are terminal (a trigger rejects any later event)."""

    policy = models.ForeignKey(Policy, on_delete=models.PROTECT, related_name="events")
    kind = models.CharField(max_length=24)
    occurred_on = models.DateField()
    amount = models.DecimalField(null=True, blank=True, **MONEY)
    entry_id = models.UUIDField(null=True, blank=True)
    notice_document_id = models.UUIDField(null=True, blank=True)
    successor_policy_id = models.UUIDField(null=True, blank=True)
    notes = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "insurance_policy_event"
        base_manager_name = "unscoped"
        indexes = [models.Index(fields=["policy", "occurred_on"], name="ins_event_policy")]


class PolicyDocument(InsuranceModel):
    """A vault document linked to a policy (the vault owns the file)."""

    policy = models.ForeignKey(Policy, on_delete=models.PROTECT, related_name="documents")
    document_id = models.UUIDField()

    class Meta:
        db_table = "insurance_policy_document"
        base_manager_name = "unscoped"
        constraints = [
            models.UniqueConstraint(fields=["policy", "document_id"], name="ins_doc_once")
        ]


class InsuranceSettings(InsuranceModel):
    renewal_reminder_days = models.JSONField(default=list)
    urgent_days_before_grace_end = models.IntegerField(default=7)
    stale_value_months = models.IntegerField(default=15)
    match_tolerance_amount = models.DecimalField(default=1, **MONEY)
    match_window_days = models.IntegerField(default=10)
    share_coverage_view_with_members = models.BooleanField(default=False)
    default_grace_days_by_type = models.JSONField(default=dict)

    class Meta:
        db_table = "insurance_settings"
        base_manager_name = "unscoped"
        constraints = [models.UniqueConstraint(fields=["tenant_id"], name="ins_settings_tenant")]
