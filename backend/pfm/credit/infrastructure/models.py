"""Credit tables (data-model.md). Every table is tenant-owned and covered by row-level security.

All of it is credit data: row visibility is `credit.application.access.can_view_member` and nothing
else (no grants). References into other modules (documents, people, platform records) are plain
UUID columns with foreign keys added in the security migration, so no foreign model is imported.
"""

from __future__ import annotations

from typing import Any

from django.db import models

from pfm.common.ids import uuid7
from pfm.common.tenancy import TenantOwnedModel

MONEY: dict[str, Any] = {"max_digits": 19, "decimal_places": 4}
PERCENT: dict[str, Any] = {"max_digits": 9, "decimal_places": 6}

BUREAUS = ["cibil", "experian", "equifax", "crif"]


class CreditModel(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        abstract = True
        base_manager_name = "unscoped"


class BureauReport(CreditModel):
    member_id = models.UUIDField(db_index=True)
    document_id = models.UUIDField()
    bureau = models.CharField(max_length=10, null=True, blank=True)
    report_date = models.DateField(null=True, blank=True)
    score = models.SmallIntegerField(null=True, blank=True)
    score_status = models.CharField(max_length=32, default="not_read")
    score_min = models.SmallIntegerField(null=True, blank=True)
    score_max = models.SmallIntegerField(null=True, blank=True)
    score_version_label = models.CharField(max_length=100, null=True, blank=True)
    state = models.CharField(max_length=12, default="reading")
    reader_id = models.CharField(max_length=100, null=True, blank=True)
    reader_version = models.CharField(max_length=40, null=True, blank=True)
    read_method = models.CharField(max_length=20, null=True, blank=True)
    check_result = models.JSONField(default=dict)
    report_ref_hash = models.BinaryField(null=True, blank=True)
    duplicate_of_id = models.UUIDField(null=True, blank=True)
    source = models.CharField(max_length=10, default="upload")
    received_at = models.DateTimeField()
    recorded_at = models.DateTimeField(null=True, blank=True)
    identity_check = models.CharField(max_length=14, null=True, blank=True)
    summary = models.JSONField(default=dict)
    superseded_reason = models.CharField(max_length=40, null=True, blank=True)
    cross_check_done = models.BooleanField(default=False)
    cross_check_providers = models.JSONField(default=list)
    unknown_account_count = models.IntegerField(default=0)
    possible_match_count = models.IntegerField(default=0)

    class Meta(CreditModel.Meta):
        db_table = "credit_report"
        constraints = [
            models.UniqueConstraint(fields=["tenant_id", "document_id"], name="credit_report_doc"),
            models.CheckConstraint(
                condition=models.Q(
                    state__in=[
                        "reading",
                        "needs_review",
                        "recorded",
                        "duplicate",
                        "superseded",
                        "failed",
                    ]
                ),
                name="credit_report_state",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    score_status__in=["scored", "no_score_insufficient_history", "not_read"]
                ),
                name="credit_report_score_status",
            ),
            models.CheckConstraint(
                condition=models.Q(bureau__isnull=True) | models.Q(bureau__in=BUREAUS),
                name="credit_report_bureau",
            ),
            models.CheckConstraint(
                condition=models.Q(score__isnull=True)
                | models.Q(score_min__isnull=True)
                | models.Q(score_max__isnull=True)
                | models.Q(score__gte=models.F("score_min"), score__lte=models.F("score_max")),
                name="credit_report_score_in_scale",
            ),
            models.CheckConstraint(
                condition=~models.Q(state="recorded") | models.Q(report_date__isnull=False),
                name="credit_report_recorded_dated",
            ),
        ]


class ReportPersonalDetail(CreditModel):
    report = models.ForeignKey(BureauReport, on_delete=models.CASCADE, related_name="details")
    kind = models.CharField(max_length=10)
    value_ct = models.BinaryField()
    masked = models.CharField(max_length=300)
    position = models.SmallIntegerField(default=0)

    class Meta(CreditModel.Meta):
        db_table = "credit_report_personal_detail"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    kind__in=["name", "pan", "dob", "address", "phone", "email", "other_id"]
                ),
                name="credit_detail_kind",
            )
        ]


class ReportAccount(CreditModel):
    report = models.ForeignKey(BureauReport, on_delete=models.CASCADE, related_name="accounts")
    tradeline_key = models.BinaryField()
    lender_name = models.CharField(max_length=200)
    lender_institution_code = models.CharField(max_length=40, null=True, blank=True)
    bureau_account_type = models.CharField(max_length=100)
    platform_kind = models.CharField(max_length=20, null=True, blank=True)
    ownership = models.CharField(max_length=16, default="individual")
    number_masked = models.CharField(max_length=40, null=True, blank=True)
    number_last4 = models.CharField(max_length=4, null=True, blank=True)
    open_date = models.DateField(null=True, blank=True)
    close_date = models.DateField(null=True, blank=True)
    date_reported = models.DateField(null=True, blank=True)
    sanctioned_amount = models.DecimalField(null=True, blank=True, **MONEY)
    credit_limit = models.DecimalField(null=True, blank=True, **MONEY)
    current_balance = models.DecimalField(null=True, blank=True, **MONEY)
    overdue_amount = models.DecimalField(null=True, blank=True, **MONEY)
    currency = models.CharField(max_length=3, default="INR")
    bureau_status = models.CharField(max_length=100, null=True, blank=True)
    status_class = models.CharField(max_length=10, default="unknown")
    adverse_label = models.CharField(max_length=20, null=True, blank=True)
    revolving = models.BooleanField(default=False)
    position = models.SmallIntegerField(default=0)
    # The only mutable columns: the cross-check service and owner decisions change them.
    match_state = models.CharField(max_length=14, default="unknown")
    matched_record_ref = models.JSONField(null=True, blank=True)
    match_evidence = models.JSONField(default=dict)
    match_decision_source = models.CharField(max_length=8, null=True, blank=True)

    class Meta(CreditModel.Meta):
        db_table = "credit_report_account"
        indexes = [models.Index(fields=["tenant_id", "tradeline_key"], name="credit_acct_key")]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    ownership__in=["individual", "joint", "guarantor", "authorised_user", "unknown"]
                ),
                name="credit_acct_ownership",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    match_state__in=["matched", "possible_match", "unknown", "not_applicable"]
                ),
                name="credit_acct_match_state",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    status_class__in=["normal", "late", "adverse", "closed", "unknown"]
                ),
                name="credit_acct_status_class",
            ),
        ]


class ReportPaymentMonth(CreditModel):
    report_account = models.ForeignKey(
        ReportAccount, on_delete=models.CASCADE, related_name="months"
    )
    month = models.DateField()
    days_past_due = models.SmallIntegerField(null=True, blank=True)
    status_code = models.CharField(max_length=20, null=True, blank=True)
    month_class = models.CharField(max_length=10, db_column="class")

    class Meta(CreditModel.Meta):
        db_table = "credit_report_payment_month"
        constraints = [
            models.UniqueConstraint(fields=["report_account", "month"], name="credit_month_unique"),
            models.CheckConstraint(
                condition=models.Q(month_class__in=["on_time", "late", "adverse", "no_data"]),
                name="credit_month_class",
            ),
        ]


class ReportEnquiry(CreditModel):
    report = models.ForeignKey(BureauReport, on_delete=models.CASCADE, related_name="enquiries")
    enquiry_key = models.BinaryField()
    enquiry_date = models.DateField()
    lender_name = models.CharField(max_length=200)
    lender_institution_code = models.CharField(max_length=40, null=True, blank=True)
    purpose = models.CharField(max_length=100, null=True, blank=True)
    amount = models.DecimalField(null=True, blank=True, **MONEY)
    recognised = models.CharField(max_length=14, default="unmarked")

    class Meta(CreditModel.Meta):
        db_table = "credit_report_enquiry"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(recognised__in=["unmarked", "recognised", "not_recognised"]),
                name="credit_enquiry_recognised",
            )
        ]


class EnquiryMark(CreditModel):
    member_id = models.UUIDField()
    enquiry_key = models.BinaryField()
    recognised = models.CharField(max_length=14)
    marked_at = models.DateTimeField()
    marked_by = models.CharField(max_length=64)

    class Meta(CreditModel.Meta):
        db_table = "credit_enquiry_mark"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "member_id", "enquiry_key"], name="credit_mark_unique"
            ),
            models.CheckConstraint(
                condition=models.Q(recognised__in=["recognised", "not_recognised"]),
                name="credit_mark_value",
            ),
        ]


class AccountLink(CreditModel):
    member_id = models.UUIDField()
    tradeline_key = models.BinaryField()
    decision = models.CharField(max_length=16)
    platform_record_ref = models.JSONField(null=True, blank=True)
    active = models.BooleanField(default=True)
    decided_at = models.DateTimeField()
    decided_by = models.CharField(max_length=64)

    class Meta(CreditModel.Meta):
        db_table = "credit_account_link"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "member_id", "tradeline_key"],
                condition=models.Q(active=True),
                name="credit_link_active_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(decision__in=["linked", "not_mine", "expected_absent"]),
                name="credit_link_decision",
            ),
            models.CheckConstraint(
                condition=~models.Q(decision="linked")
                | models.Q(platform_record_ref__isnull=False),
                name="credit_link_needs_record",
            ),
        ]


class CrossCheckFlag(CreditModel):
    report = models.ForeignKey(BureauReport, on_delete=models.CASCADE, related_name="flags")
    member_id = models.UUIDField(db_index=True)
    kind = models.CharField(max_length=30)
    subject_key = models.CharField(max_length=200)
    report_account_id = models.UUIDField(null=True, blank=True)
    enquiry_id = models.UUIDField(null=True, blank=True)
    platform_record_ref = models.JSONField(null=True, blank=True)
    details = models.JSONField(default=dict)
    severity = models.CharField(max_length=10)
    state = models.CharField(max_length=12, default="open")
    cleared_reason = models.CharField(max_length=200, null=True, blank=True)
    first_seen_report_id = models.UUIDField()
    state_changed_at = models.DateTimeField(null=True, blank=True)
    state_changed_by = models.CharField(max_length=64, null=True, blank=True)

    class Meta(CreditModel.Meta):
        db_table = "credit_flag"
        constraints = [
            models.UniqueConstraint(
                fields=["report", "kind", "subject_key"], name="credit_flag_unique"
            ),
            models.CheckConstraint(
                condition=models.Q(
                    kind__in=[
                        "unknown_account",
                        "possible_match_unconfirmed",
                        "late_payment",
                        "adverse_status",
                        "overdue_amount",
                        "balance_difference",
                        "closed_reported_open",
                        "guarantor_or_joint",
                        "unrecognised_enquiry",
                        "missing_from_report",
                        "identity_mismatch",
                    ]
                ),
                name="credit_flag_kind",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    state__in=[
                        "open",
                        "acknowledged",
                        "disputed",
                        "resolved",
                        "dismissed",
                        "cleared",
                    ]
                ),
                name="credit_flag_state",
            ),
            models.CheckConstraint(
                condition=models.Q(severity__in=["attention", "review", "info"]),
                name="credit_flag_severity",
            ),
        ]


class Dispute(CreditModel):
    member_id = models.UUIDField(db_index=True)
    flag_id = models.UUIDField(null=True, blank=True)
    enquiry_id = models.UUIDField(null=True, blank=True)
    report_account_id = models.UUIDField(null=True, blank=True)
    bureau = models.CharField(max_length=10)
    raised_on = models.DateField()
    reference = models.CharField(max_length=120, null=True, blank=True)
    status = models.CharField(max_length=10, default="open")
    resolved_on = models.DateField(null=True, blank=True)
    resolution_suggested_by_report_id = models.UUIDField(null=True, blank=True)
    notes = models.TextField(null=True, blank=True)
    last_reviewed_on = models.DateField()

    class Meta(CreditModel.Meta):
        db_table = "credit_dispute"
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(
                        flag_id__isnull=False,
                        enquiry_id__isnull=True,
                        report_account_id__isnull=True,
                    )
                    | models.Q(
                        flag_id__isnull=True,
                        enquiry_id__isnull=False,
                        report_account_id__isnull=True,
                    )
                    | models.Q(
                        flag_id__isnull=True,
                        enquiry_id__isnull=True,
                        report_account_id__isnull=False,
                    )
                ),
                name="credit_dispute_one_subject",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=["open", "resolved", "rejected"]),
                name="credit_dispute_status",
            ),
            models.CheckConstraint(
                condition=models.Q(status="open") | models.Q(resolved_on__isnull=False),
                name="credit_dispute_resolved_on",
            ),
            models.CheckConstraint(
                condition=models.Q(bureau__in=BUREAUS), name="credit_dispute_bureau"
            ),
        ]


class Suggestion(CreditModel):
    member_id = models.UUIDField(db_index=True)
    rule_id = models.CharField(max_length=60)
    rule_version = models.CharField(max_length=20)
    dataset_version = models.CharField(max_length=60)
    subject_key = models.CharField(max_length=200)
    report_id = models.UUIDField(null=True, blank=True)
    facts = models.JSONField(default=list)
    facts_hash = models.CharField(max_length=64)
    text = models.TextField()
    linked_flag_id = models.UUIDField(null=True, blank=True)
    linked_record_ref = models.JSONField(null=True, blank=True)
    state = models.CharField(max_length=10, default="shown")
    state_changed_at = models.DateTimeField(null=True, blank=True)
    state_changed_by = models.CharField(max_length=64, null=True, blank=True)

    class Meta(CreditModel.Meta):
        db_table = "credit_suggestion"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "member_id", "rule_id", "subject_key", "facts_hash"],
                name="credit_suggestion_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(state__in=["shown", "dismissed", "done"]),
                name="credit_suggestion_state",
            ),
        ]


class LenderAlias(CreditModel):
    alias_norm = models.CharField(max_length=200)
    institution_code = models.CharField(max_length=40)
    source = models.CharField(max_length=20, default="owner_confirmed")

    class Meta(CreditModel.Meta):
        db_table = "credit_lender_alias"
        constraints = [
            models.UniqueConstraint(fields=["tenant_id", "alias_norm"], name="credit_alias_unique")
        ]


class CreditSetting(CreditModel):
    utilisation_threshold = models.DecimalField(default="0.30", **PERCENT)
    balance_difference_tolerance = models.DecimalField(default="1.00", **MONEY)
    closed_open_delay_days = models.SmallIntegerField(default=45)
    dispute_review_interval_days = models.SmallIntegerField(default=30)
    rule_switches = models.JSONField(default=dict)
    non_reporting_kinds = models.JSONField(default=list)
    integration_enabled = models.BooleanField(default=False)

    class Meta(CreditModel.Meta):
        db_table = "credit_setting"
        constraints = [
            models.UniqueConstraint(fields=["tenant_id"], name="credit_setting_tenant"),
            models.CheckConstraint(
                condition=models.Q(integration_enabled=False), name="credit_integration_off"
            ),
        ]


class CreditMemberSetting(CreditModel):
    member_id = models.UUIDField()
    refresh_interval_months = models.SmallIntegerField(default=3)

    class Meta(CreditModel.Meta):
        db_table = "credit_member_setting"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "member_id"], name="credit_member_setting_unique"
            ),
            models.CheckConstraint(
                condition=models.Q(refresh_interval_months__gte=1, refresh_interval_months__lte=24),
                name="credit_refresh_range",
            ),
        ]
