"""Premium tables. A premium is paid only through a payment that references a posted entry."""

from __future__ import annotations

from django.db import models
from django.db.models import Q

from pfm.insurance.infrastructure.models.base import MONEY, InsuranceModel
from pfm.insurance.infrastructure.models.policy import Policy


class PremiumSchedule(InsuranceModel):
    policy = models.OneToOneField(Policy, on_delete=models.PROTECT, related_name="schedule")
    amount = models.DecimalField(**MONEY)
    frequency = models.CharField(max_length=12)
    first_due_date = models.DateField()
    default_payer_person_id = models.UUIDField(null=True, blank=True)
    payee_hint = models.CharField(max_length=200, null=True, blank=True)
    change_reason = models.TextField(null=True, blank=True)
    obligation_id = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "insurance_premium_schedule"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(
                condition=Q(
                    frequency__in=["single", "monthly", "quarterly", "half_yearly", "yearly"]
                ),
                name="ins_sched_frequency",
            ),
            models.CheckConstraint(condition=Q(amount__gte=0), name="ins_sched_amount"),
        ]


class PremiumDue(InsuranceModel):
    policy = models.ForeignKey(Policy, on_delete=models.PROTECT, related_name="dues")
    period_label = models.CharField(max_length=20)
    due_date = models.DateField()
    amount = models.DecimalField(**MONEY)
    grace_end_date = models.DateField(null=True, blank=True)
    obligation_id = models.UUIDField(null=True, blank=True)
    skipped_reason = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "insurance_premium_due"
        base_manager_name = "unscoped"
        constraints = [
            models.UniqueConstraint(fields=["policy", "due_date"], name="ins_due_once"),
            models.CheckConstraint(condition=Q(amount__gte=0), name="ins_due_amount"),
        ]


class PremiumPayment(InsuranceModel):
    due = models.ForeignKey(PremiumDue, on_delete=models.PROTECT, related_name="payments")
    entry_id = models.UUIDField()  # NOT NULL: no payment without a matched posted entry (SC-002)
    amount = models.DecimalField(**MONEY)
    payer_person_id = models.UUIDField()
    matched_by = models.CharField(max_length=8)
    voided_at = models.DateTimeField(null=True, blank=True)
    void_reason = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "insurance_premium_payment"
        base_manager_name = "unscoped"
        constraints = [
            models.UniqueConstraint(
                fields=["due", "entry_id"],
                condition=Q(voided_at__isnull=True),
                name="ins_payment_once",
            ),
            models.CheckConstraint(
                condition=Q(matched_by__in=["auto", "owner"]), name="ins_pay_by"
            ),
            models.CheckConstraint(condition=Q(amount__gt=0), name="ins_pay_amount"),
            models.CheckConstraint(
                condition=Q(voided_at__isnull=True) | ~Q(void_reason=""), name="ins_pay_void_reason"
            ),
        ]
