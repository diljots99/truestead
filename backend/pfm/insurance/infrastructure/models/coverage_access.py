"""Coverage rules and targets, access grants and document-reading suggestions."""

from __future__ import annotations

from django.db import models
from django.db.models import Q

from pfm.insurance.infrastructure.models.base import MONEY, InsuranceModel
from pfm.insurance.infrastructure.models.policy import Policy

COVER_TYPES = ["life", "health", "critical_illness", "personal_accident"]
BASES = [
    "income_multiple",
    "income_multiple_plus_loans",
    "fixed_amount_per_family",
    "fixed_amount_per_person",
    "fixed_amount",
]


class CoverageRule(InsuranceModel):
    cover_type = models.CharField(max_length=20)
    label = models.CharField(max_length=300)
    basis = models.CharField(max_length=30)
    min_value = models.DecimalField(**MONEY)
    max_value = models.DecimalField(**MONEY)
    active = models.BooleanField(default=True)

    class Meta:
        db_table = "insurance_coverage_rule"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(condition=Q(cover_type__in=COVER_TYPES), name="ins_rule_type"),
            models.CheckConstraint(condition=Q(basis__in=BASES), name="ins_rule_basis"),
            models.CheckConstraint(
                condition=Q(min_value__lte=models.F("max_value")), name="ins_rule_range"
            ),
        ]


class CoverageTarget(InsuranceModel):
    cover_type = models.CharField(max_length=20)
    scope = models.CharField(max_length=8)
    person_id = models.UUIDField(null=True, blank=True)
    basis = models.CharField(max_length=30)
    parameter = models.DecimalField(**MONEY)
    source = models.CharField(max_length=14)
    rule = models.ForeignKey(CoverageRule, null=True, blank=True, on_delete=models.PROTECT)
    rule_label_snapshot = models.CharField(max_length=300, null=True, blank=True)
    adopted_at = models.DateTimeField()
    retired_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "insurance_coverage_target"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(condition=Q(cover_type__in=COVER_TYPES), name="ins_target_type"),
            models.CheckConstraint(condition=Q(basis__in=BASES), name="ins_target_basis"),
            models.CheckConstraint(
                condition=Q(scope__in=["person", "family"]), name="ins_target_scope"
            ),
            models.CheckConstraint(
                condition=Q(source__in=["owner", "rule_of_thumb"]), name="ins_target_source"
            ),
            models.CheckConstraint(
                condition=Q(scope="family") | Q(person_id__isnull=False), name="ins_target_person"
            ),
            models.CheckConstraint(condition=Q(parameter__gt=0), name="ins_target_param"),
        ]


class PolicyAccessGrant(InsuranceModel):
    grantee_person_id = models.UUIDField()
    granted_by = models.UUIDField()
    expires_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=10, default="active")
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "insurance_access_grant"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["active", "expired", "revoked"]), name="ins_grant_status"
            )
        ]


class PolicyAccessGrantArea(InsuranceModel):
    grant = models.ForeignKey(PolicyAccessGrant, on_delete=models.PROTECT, related_name="areas")
    policy = models.ForeignKey(Policy, on_delete=models.PROTECT)
    area = models.CharField(max_length=10)
    access = models.CharField(max_length=10)

    class Meta:
        db_table = "insurance_access_grant_area"
        base_manager_name = "unscoped"
        constraints = [
            models.UniqueConstraint(fields=["grant", "policy", "area"], name="ins_grant_area_once"),
            models.CheckConstraint(
                condition=Q(area__in=["details", "premiums", "claims", "documents", "nominees"]),
                name="ins_grant_area",
            ),
            models.CheckConstraint(
                condition=Q(access__in=["read", "read_write"]), name="ins_grant_access"
            ),
        ]


class PolicySuggestion(InsuranceModel):
    document_id = models.UUIDField()
    document_kind = models.CharField(max_length=20)
    reader = models.CharField(max_length=100)
    payload_ciphertext = models.BinaryField()
    matched_policy_id = models.UUIDField(null=True, blank=True)
    status = models.CharField(max_length=10, default="pending")
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "insurance_suggestion"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["pending", "confirmed", "dismissed"]),
                name="ins_sugg_status",
            ),
            models.CheckConstraint(
                condition=Q(
                    document_kind__in=[
                        "policy_schedule",
                        "premium_notice",
                        "renewal_notice",
                        "yearly_statement",
                    ]
                ),
                name="ins_sugg_kind",
            ),
        ]
