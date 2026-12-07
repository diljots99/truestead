"""Tax tables (data-model.md). The rule-set table is shared reference data, immutable and
read-only to the application role; every other table is tenant-owned with row-level security.
Append-only tables are protected by triggers. Tax stores no copy of another module's facts."""

from __future__ import annotations

from django.db import models
from django.db.models import Q

from pfm.common.ids import uuid7
from pfm.common.tenancy import TenantOwnedModel


class RuleSetVersion(models.Model):
    """Shared and immutable: inserted only through the tax_publish_rule_set() function."""

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    assessment_year = models.IntegerField()
    version = models.PositiveIntegerField()
    content = models.JSONField()
    content_hash = models.CharField(max_length=64)
    supersedes = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT)
    change_summary = models.TextField(default="")
    published_at = models.DateTimeField()
    published_by_ref = models.CharField(max_length=64)

    class Meta:
        db_table = "tax_rule_set_version"
        constraints = [
            models.UniqueConstraint(fields=["assessment_year", "version"], name="tax_rsv_version"),
            models.UniqueConstraint(
                fields=["assessment_year", "content_hash"], name="tax_rsv_hash"
            ),
        ]


class Profile(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    person_id = models.UUIDField()
    date_of_birth = models.DateField(null=True, blank=True)
    residential_status = models.CharField(max_length=10)
    pan_encrypted = models.BinaryField(null=True, blank=True)
    pan_last4 = models.CharField(max_length=4, null=True, blank=True)
    interest_basis = models.CharField(max_length=10, default="receipt")
    valid_from = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "tax_profile"
        base_manager_name = "unscoped"
        indexes = [
            models.Index(fields=["tenant_id", "person_id", "valid_from"], name="tax_prof_idx")
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(residential_status__in=["resident", "other"]), name="tax_prof_status"
            ),
            models.CheckConstraint(
                condition=Q(interest_basis__in=["receipt", "accrual"]), name="tax_prof_basis"
            ),
        ]


class OwnerEntry(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    person_id = models.UUIDField()
    financial_year = models.IntegerField()
    kind = models.CharField(max_length=24)
    label = models.CharField(max_length=200)
    amount = models.DecimalField(max_digits=19, decimal_places=4, null=True, blank=True)
    attrs = models.JSONField(default=dict)
    landlord_pan_encrypted = models.BinaryField(null=True, blank=True)
    landlord_pan_last4 = models.CharField(max_length=4, null=True, blank=True)
    supersedes = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT)
    deleted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "tax_owner_entry"
        base_manager_name = "unscoped"
        indexes = [
            models.Index(fields=["tenant_id", "person_id", "financial_year"], name="tax_oe_idx")
        ]


class DeductionClassification(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    person_id = models.UUIDField()
    financial_year = models.IntegerField()
    source_ref = models.JSONField()
    source_key = models.CharField(max_length=200)
    decision = models.CharField(max_length=10)
    section = models.CharField(max_length=64, null=True, blank=True)
    note = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "tax_deduction_classification"
        base_manager_name = "unscoped"
        indexes = [
            models.Index(
                fields=["tenant_id", "person_id", "financial_year", "source_key"], name="tax_dc_idx"
            )
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(decision__in=["confirmed", "rejected"]), name="tax_dc_decision"
            ),
            models.CheckConstraint(
                condition=~Q(decision="confirmed") | Q(section__isnull=False), name="tax_dc_section"
            ),
        ]


class AdvanceInstalment(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    person_id = models.UUIDField()
    financial_year = models.IntegerField()
    sequence = models.PositiveSmallIntegerField()
    due_date = models.DateField()
    cumulative_percent = models.DecimalField(max_digits=7, decimal_places=4)
    expected_amount = models.DecimalField(max_digits=19, decimal_places=4)
    obligation_ref = models.JSONField(null=True, blank=True)
    rule_set_version = models.ForeignKey(RuleSetVersion, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "tax_advance_instalment"
        base_manager_name = "unscoped"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "person_id", "financial_year", "sequence"],
                name="tax_inst_once",
            )
        ]


class Payment(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    person_id = models.UUIDField()
    financial_year = models.IntegerField()
    kind = models.CharField(max_length=20)
    ledger_entry_ref = models.JSONField()
    ledger_entry_key = models.CharField(max_length=200)
    challan_document_id = models.UUIDField(null=True, blank=True)
    instalment = models.ForeignKey(
        AdvanceInstalment, null=True, blank=True, on_delete=models.PROTECT
    )
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "tax_payment"
        base_manager_name = "unscoped"
        constraints = [
            models.UniqueConstraint(fields=["tenant_id", "ledger_entry_key"], name="tax_pay_once"),
            models.CheckConstraint(
                condition=Q(kind__in=["advance_tax", "self_assessment", "tds_other"]),
                name="tax_pay_kind",
            ),
        ]


class Snapshot(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    person_id = models.UUIDField()
    financial_year = models.IntegerField()
    label = models.CharField(max_length=200, null=True, blank=True)
    rule_set_version = models.ForeignKey(RuleSetVersion, on_delete=models.PROTECT)
    rule_set_hash = models.CharField(max_length=64)
    rule_set_approval_state = models.CharField(max_length=30)
    engine_version = models.CharField(max_length=40)
    inputs = models.JSONField()
    result = models.JSONField()
    basis_date = models.DateField()
    supersedes = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT)
    result_hash = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "tax_estimate_snapshot"
        base_manager_name = "unscoped"
        indexes = [
            models.Index(fields=["tenant_id", "person_id", "financial_year"], name="tax_snap_idx")
        ]


class RuleSetDraft(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    assessment_year = models.IntegerField()
    content = models.JSONField()
    submitted_by = models.CharField(max_length=64)
    status = models.CharField(max_length=20)
    check_report = models.JSONField(default=dict)
    content_hash = models.CharField(max_length=64)
    published_version = models.ForeignKey(
        RuleSetVersion, null=True, blank=True, on_delete=models.PROTECT
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "tax_rule_set_draft"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(
                condition=Q(
                    status__in=[
                        "submitted",
                        "invalid",
                        "checked_failed",
                        "checked_passed",
                        "published",
                        "withdrawn",
                    ]
                ),
                name="tax_draft_status",
            )
        ]


class Approval(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    rule_set_version = models.ForeignKey(RuleSetVersion, on_delete=models.PROTECT)
    content_hash = models.CharField(max_length=64)
    kind = models.CharField(max_length=10)
    approved_by = models.CharField(max_length=64)
    approved_at = models.DateTimeField()

    class Meta:
        db_table = "tax_rule_set_approval"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(
                condition=Q(kind__in=["approved", "revoked"]), name="tax_appr_kind"
            )
        ]


class CaVerification(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    rule_set_version = models.ForeignKey(RuleSetVersion, on_delete=models.PROTECT)
    verifier_name = models.CharField(max_length=200)
    verified_on = models.DateField()
    note = models.TextField(null=True, blank=True)
    recorded_by = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "tax_ca_verification"
        base_manager_name = "unscoped"


class AisImport(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    person_id = models.UUIDField()
    financial_year = models.IntegerField()
    document_id = models.UUIDField()
    kind = models.CharField(max_length=10)
    reader = models.CharField(max_length=60)
    status = models.CharField(max_length=14)
    read_at = models.DateTimeField()

    class Meta:
        db_table = "tax_ais_import"
        base_manager_name = "unscoped"
        constraints = [
            models.UniqueConstraint(fields=["tenant_id", "document_id"], name="tax_ais_doc_once"),
            models.CheckConstraint(
                condition=Q(status__in=["read", "needs_review", "failed"]), name="tax_ais_status"
            ),
        ]


class AisItem(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    ais_import = models.ForeignKey(AisImport, on_delete=models.PROTECT, related_name="items")
    category = models.CharField(max_length=60)
    source_name = models.CharField(max_length=200)
    source_ref_hash = models.CharField(max_length=64, default="")
    period_from = models.DateField()
    period_to = models.DateField()
    reported_amount = models.DecimalField(max_digits=19, decimal_places=4)
    reported_tds = models.DecimalField(max_digits=19, decimal_places=4, null=True, blank=True)
    match_status = models.CharField(max_length=24)
    matched_fact_ref = models.JSONField(null=True, blank=True)
    platform_amount = models.DecimalField(max_digits=19, decimal_places=4, null=True, blank=True)
    suggestion = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "tax_ais_item"
        base_manager_name = "unscoped"


class AisItemNote(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    item = models.ForeignKey(AisItem, on_delete=models.PROTECT, related_name="notes")
    state = models.CharField(max_length=10)
    note = models.TextField(null=True, blank=True)
    linked_fact_ref = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "tax_ais_item_note"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(
                condition=Q(state__in=["explained", "reopened"]), name="tax_note_state"
            )
        ]


class Pack(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    person_id = models.UUIDField()
    financial_year = models.IntegerField()
    snapshot = models.ForeignKey(Snapshot, null=True, blank=True, on_delete=models.PROTECT)
    basis_date = models.DateField()
    pan_mode = models.CharField(max_length=6, default="masked")
    status = models.CharField(max_length=10, default="queued")
    xlsx_document_id = models.UUIDField(null=True, blank=True)
    pdf_document_id = models.UUIDField(null=True, blank=True)
    requested_by = models.CharField(max_length=64)
    built_at = models.DateTimeField(null=True, blank=True)
    failure_reason = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "tax_summary_pack"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["queued", "building", "ready", "failed"]),
                name="tax_pack_status",
            ),
            models.CheckConstraint(
                condition=Q(pan_mode__in=["masked", "full"]), name="tax_pack_pan"
            ),
        ]
