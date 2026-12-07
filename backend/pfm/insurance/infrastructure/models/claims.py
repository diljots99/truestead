"""Values, claims and check-ups. Values and claim events are append-only."""

from __future__ import annotations

from django.db import models
from django.db.models import Q

from pfm.insurance.infrastructure.models.base import MONEY, InsuranceModel
from pfm.insurance.infrastructure.models.policy import Policy


class PolicyValue(InsuranceModel):
    policy = models.ForeignKey(Policy, on_delete=models.PROTECT, related_name="values")
    value_kind = models.CharField(max_length=10)
    amount = models.DecimalField(**MONEY)
    as_of_date = models.DateField()
    source = models.CharField(max_length=20)
    document_id = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "insurance_policy_value"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(
                condition=Q(value_kind__in=["surrender", "fund"]), name="ins_value_kind"
            ),
            models.CheckConstraint(
                condition=Q(source__in=["annual_statement", "notice", "owner_entry"]),
                name="ins_value_source",
            ),
            models.CheckConstraint(condition=Q(amount__gte=0), name="ins_value_amount"),
        ]


class Claim(InsuranceModel):
    policy = models.ForeignKey(Policy, on_delete=models.PROTECT, related_name="claims")
    person_id = models.UUIDField(null=True, blank=True)
    asset_id = models.UUIDField(null=True, blank=True)
    event_date = models.DateField()
    claim_kind = models.CharField(max_length=14)
    provider_name = models.CharField(max_length=200, null=True, blank=True)
    claimed_amount = models.DecimalField(**MONEY)
    insurer_paid_amount = models.DecimalField(null=True, blank=True, **MONEY)
    claim_reference_ciphertext = models.BinaryField(null=True, blank=True)
    claim_reference_last4 = models.CharField(max_length=4, null=True, blank=True)
    receivable_posted_entry_id = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "insurance_claim"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(
                condition=Q(claim_kind__in=["cashless", "reimbursement"]), name="ins_claim_kind"
            ),
            models.CheckConstraint(
                condition=Q(person_id__isnull=True) | Q(asset_id__isnull=True),
                name="ins_claim_subject",
            ),
            models.CheckConstraint(condition=Q(claimed_amount__gte=0), name="ins_claim_amount"),
        ]


class ClaimEvent(InsuranceModel):
    claim = models.ForeignKey(Claim, on_delete=models.PROTECT, related_name="events")
    kind = models.CharField(max_length=10)
    occurred_on = models.DateField()
    amount = models.DecimalField(null=True, blank=True, **MONEY)
    deduction_amount = models.DecimalField(null=True, blank=True, **MONEY)
    deduction_reason = models.TextField(null=True, blank=True)
    settlement_entry_id = models.UUIDField(null=True, blank=True)
    writeback_entry_id = models.UUIDField(null=True, blank=True)
    document_id = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "insurance_claim_event"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(
                condition=Q(
                    kind__in=["filed", "queried", "approved", "settled", "rejected", "closed"]
                ),
                name="ins_cevent_kind",
            )
        ]


class ClaimExpenseLink(InsuranceModel):
    claim = models.ForeignKey(Claim, on_delete=models.PROTECT, related_name="expense_links")
    entry_id = models.UUIDField()
    amount = models.DecimalField(**MONEY)

    class Meta:
        db_table = "insurance_claim_expense_link"
        base_manager_name = "unscoped"
        constraints = [
            models.UniqueConstraint(fields=["claim", "entry_id"], name="ins_claim_link_once"),
            models.CheckConstraint(condition=Q(amount__gt=0), name="ins_claim_link_amount"),
        ]


class PreventiveCheckup(InsuranceModel):
    person_id = models.UUIDField()
    policy = models.ForeignKey(Policy, null=True, blank=True, on_delete=models.PROTECT)
    checkup_date = models.DateField()
    amount = models.DecimalField(**MONEY)
    payer_person_id = models.UUIDField()
    entry_id = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "insurance_preventive_checkup"
        base_manager_name = "unscoped"
        constraints = [models.CheckConstraint(condition=Q(amount__gt=0), name="ins_checkup_amount")]
