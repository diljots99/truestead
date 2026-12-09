"""Property management tables (data-model.md). No table stores a balance, status derived from
payments, ageing, P&L or yield: those are computed on read.

References into other modules (F15 asset, F10 obligation, F09 document, F01 entry and account,
Person) are UUID columns without database foreign keys.
"""

from __future__ import annotations

from typing import Any

from django.db import models
from django.db.models import Q

from pfm.common.ids import uuid7
from pfm.common.tenancy import TenantOwnedModel

USES = ["self_occupied", "let_out", "partly_let", "vacant"]
TENANCY_STATUSES = ["upcoming", "active", "notice", "closed"]


def _money(**kw: Any) -> models.DecimalField[Any, Any]:
    return models.DecimalField(max_digits=19, decimal_places=4, **kw)


class Base(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        abstract = True
        base_manager_name = "unscoped"


class ManagedProperty(Base):
    asset_id = models.UUIDField()
    name = models.CharField(max_length=120, default="")
    use = models.CharField(max_length=20, default="vacant")
    person_in_charge_id = models.UUIDField()
    contact_for_tenants = models.JSONField(null=True, blank=True)
    settings = models.JSONField(default=dict)

    class Meta:
        db_table = "managed_property"
        base_manager_name = "unscoped"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "asset_id"], name="managed_property_asset"
            ),
            models.CheckConstraint(condition=Q(use__in=USES), name="managed_property_use"),
        ]


class PropertyShareSet(Base):
    property = models.ForeignKey(ManagedProperty, on_delete=models.PROTECT, related_name="+")
    kind = models.CharField(max_length=10)
    effective_from = models.DateField()
    shares = models.JSONField()
    reason = models.TextField(default="")

    class Meta:
        db_table = "property_share_set"
        base_manager_name = "unscoped"
        constraints = [
            models.UniqueConstraint(
                fields=["property", "kind", "effective_from"], name="property_share_set_unique"
            ),
            models.CheckConstraint(condition=Q(kind__in=["income", "expense"]), name="pss_kind"),
        ]


class Unit(Base):
    property = models.ForeignKey(ManagedProperty, on_delete=models.PROTECT, related_name="+")
    name = models.CharField(max_length=80)
    type = models.CharField(max_length=20)
    area_sqft = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    asking_rent = _money(null=True, blank=True)
    status = models.CharField(max_length=10, default="active")

    class Meta:
        db_table = "unit"
        base_manager_name = "unscoped"
        constraints = [
            models.UniqueConstraint(fields=["property", "name"], name="unit_name_per_property"),
            models.CheckConstraint(
                condition=Q(status__in=["active", "retired"]), name="unit_status"
            ),
        ]


class TenantParty(Base):
    person_id = models.UUIDField()
    phone_ciphertext = models.BinaryField(null=True, blank=True)
    phone_last4 = models.CharField(max_length=4, null=True, blank=True)
    pan_ciphertext = models.BinaryField(null=True, blank=True)
    pan_last4 = models.CharField(max_length=4, null=True, blank=True)
    id_number_ciphertext = models.BinaryField(null=True, blank=True)
    id_number_last4 = models.CharField(max_length=4, null=True, blank=True)
    email_ciphertext = models.BinaryField(null=True, blank=True)
    display_name = models.CharField(max_length=120)

    class Meta:
        db_table = "tenant_party"
        base_manager_name = "unscoped"


class TenantVpa(Base):
    party = models.ForeignKey(TenantParty, on_delete=models.PROTECT, related_name="+")
    upi_vpa_ciphertext = models.BinaryField()
    upi_vpa_last4 = models.CharField(max_length=4)
    upi_vpa_blind = models.CharField(max_length=64, db_index=True)

    class Meta:
        db_table = "tenant_vpa"
        base_manager_name = "unscoped"
        constraints = [
            models.UniqueConstraint(fields=["party", "upi_vpa_blind"], name="tenant_vpa_unique")
        ]


class Tenancy(Base):
    unit = models.ForeignKey(Unit, on_delete=models.PROTECT, related_name="+")
    primary_tenant = models.ForeignKey(TenantParty, on_delete=models.PROTECT, related_name="+")
    co_tenant_names = models.JSONField(default=list)
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    moved_out_on = models.DateField(null=True, blank=True)
    collection_account_id = models.UUIDField()
    collecting_person_id = models.UUIDField()
    inclusions = models.JSONField(default=list)
    lock_in_months = models.IntegerField(default=0)
    notice_days = models.IntegerField(default=0)
    agreement_document_ids = models.JSONField(default=list)
    deposit_amount = _money(default=0)
    status = models.CharField(max_length=10, default="upcoming")
    shared = models.BooleanField(default=False)
    notice_given_on = models.DateField(null=True, blank=True)
    currency = models.CharField(max_length=3, default="INR")

    class Meta:
        db_table = "tenancy"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(condition=Q(status__in=TENANCY_STATUSES), name="tenancy_status"),
            models.CheckConstraint(
                condition=Q(end_date__isnull=True) | Q(end_date__gte=models.F("start_date")),
                name="tenancy_dates",
            ),
        ]


class TenancyTerm(Base):
    tenancy = models.ForeignKey(Tenancy, on_delete=models.PROTECT, related_name="+")
    effective_from = models.DateField()
    base_rent = _money()
    due_day = models.SmallIntegerField()
    escalation_kind = models.CharField(max_length=10, default="none")
    escalation_value = models.DecimalField(max_digits=19, decimal_places=6, null=True, blank=True)
    escalation_interval_months = models.SmallIntegerField(null=True, blank=True)
    escalation_anchor = models.DateField(null=True, blank=True)
    rent_grace_days = models.SmallIntegerField(null=True, blank=True)
    reason = models.TextField(default="")

    class Meta:
        db_table = "tenancy_term"
        base_manager_name = "unscoped"
        constraints = [
            models.UniqueConstraint(
                fields=["tenancy", "effective_from"], name="tenancy_term_unique"
            ),
            models.CheckConstraint(
                condition=Q(due_day__gte=1, due_day__lte=28), name="term_due_day"
            ),
        ]


class RentDue(Base):
    tenancy = models.ForeignKey(Tenancy, on_delete=models.PROTECT, related_name="+")
    period = models.DateField()
    due_date = models.DateField()
    amount = _money()
    basis = models.CharField(max_length=10, default="contract")
    adjustment_reason = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "rent_due"
        base_manager_name = "unscoped"
        constraints = [
            models.UniqueConstraint(fields=["tenancy", "period"], name="rent_due_period"),
            models.CheckConstraint(
                condition=Q(basis__in=["contract", "escalated", "adjusted"]), name="rent_due_basis"
            ),
        ]


class RentAdjustment(Base):
    rent_due = models.ForeignKey(RentDue, on_delete=models.PROTECT, related_name="+")
    kind = models.CharField(max_length=10)
    new_amount = _money()
    reason = models.TextField()

    class Meta:
        db_table = "rent_adjustment"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(condition=Q(kind__in=["waive", "reduce"]), name="adj_kind")
        ]


class PaymentAllocation(Base):
    tenancy = models.ForeignKey(Tenancy, on_delete=models.PROTECT, related_name="+")
    entry_id = models.UUIDField()
    line_id = models.UUIDField(null=True, blank=True)
    item_type = models.CharField(max_length=10)
    item_id = models.UUIDField(null=True, blank=True)
    amount = _money()
    payer_name = models.CharField(max_length=120, null=True, blank=True)
    matched_by = models.CharField(max_length=10)
    status = models.CharField(max_length=10, default="active")
    reverses_id = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "payment_allocation"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(
                condition=Q(
                    item_type__in=["rent_due", "bill_line", "advance", "deposit", "late_fee"]
                ),
                name="alloc_item_type",
            ),
            models.CheckConstraint(
                condition=Q(status__in=["active", "reversed"]), name="alloc_status"
            ),
            models.CheckConstraint(
                condition=Q(matched_by__in=["auto", "owner", "manager"]), name="alloc_matched_by"
            ),
        ]


class LateFeeRule(Base):
    tenancy = models.ForeignKey(Tenancy, on_delete=models.PROTECT, related_name="+")
    covers = models.JSONField(default=list)
    grace_days = models.SmallIntegerField(default=0)
    basis = models.CharField(max_length=20)
    value = models.DecimalField(max_digits=19, decimal_places=6)
    cap = _money(null=True, blank=True)
    applies_from = models.DateField()
    active = models.BooleanField(default=True)

    class Meta:
        db_table = "late_fee_rule"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(
                condition=Q(basis__in=["fixed", "per_day", "percent_of_overdue"]), name="lfr_basis"
            )
        ]


class DepositEvent(Base):
    tenancy = models.ForeignKey(Tenancy, on_delete=models.PROTECT, related_name="+")
    kind = models.CharField(max_length=24)
    amount = _money()
    link_type = models.CharField(max_length=20, null=True, blank=True)
    link_id = models.UUIDField(null=True, blank=True)
    entry_id = models.UUIDField(null=True, blank=True)
    occurred_on = models.DateField()
    note = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "deposit_event"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(
                condition=Q(
                    kind__in=[
                        "received",
                        "deduction",
                        "refund",
                        "applied_to_arrears",
                        "shortfall_receivable",
                    ]
                ),
                name="deposit_kind",
            ),
            models.CheckConstraint(condition=Q(amount__gt=0), name="deposit_amount_positive"),
        ]


class MoveOut(Base):
    tenancy = models.OneToOneField(Tenancy, on_delete=models.PROTECT, related_name="+")
    moved_out_on = models.DateField()
    inspection_notes = models.TextField(default="")
    photo_document_ids = models.JSONField(default=list)
    deductions = models.JSONField(default=list)
    status = models.CharField(max_length=10, default="draft")
    refund_obligation_id = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "move_out"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(condition=Q(status__in=["draft", "settled"]), name="mo_status")
        ]


class PropertyGrant(Base):
    principal_type = models.CharField(max_length=10)
    principal_id = models.UUIDField()
    role = models.CharField(max_length=20)
    property = models.ForeignKey(ManagedProperty, on_delete=models.PROTECT, related_name="+")
    unit_id = models.UUIDField(null=True, blank=True)
    tenancy_id = models.UUIDField(null=True, blank=True)
    areas = models.JSONField(default=list)
    expires_on = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=10, default="invited")
    granted_by = models.UUIDField()
    version = models.IntegerField(default=1)
    supersedes_id = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "property_grant"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["invited", "active", "expired", "revoked"]),
                name="grant_status",
            ),
            models.CheckConstraint(
                condition=Q(role__in=["co_owner", "property_manager", "tenant"]), name="grant_role"
            ),
            models.CheckConstraint(
                condition=~Q(role="tenant") | Q(tenancy_id__isnull=False), name="grant_tenant_scope"
            ),
        ]


class PendingEntry(Base):
    property = models.ForeignKey(ManagedProperty, on_delete=models.PROTECT, related_name="+")
    area = models.CharField(max_length=20)
    payload = models.JSONField()
    submitted_by = models.UUIDField()
    status = models.CharField(max_length=10, default="pending")
    status_fact = models.CharField(max_length=10, default="Inferred")

    class Meta:
        db_table = "pending_property_entry"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["pending", "confirmed", "rejected"]), name="pending_status"
            )
        ]


class Meter(Base):
    property = models.ForeignKey(ManagedProperty, on_delete=models.PROTECT, related_name="+")
    unit_id = models.UUIDField(null=True, blank=True)
    kind = models.CharField(max_length=10)
    utility = models.CharField(max_length=20)
    identifier_ciphertext = models.BinaryField(null=True, blank=True)
    identifier_last4 = models.CharField(max_length=4, null=True, blank=True)
    allocation = models.JSONField(null=True, blank=True)
    active = models.BooleanField(default=True)
    # The connection as the owner keeps it (025). All optional.
    provider = models.CharField(max_length=80, null=True, blank=True)
    office = models.CharField(max_length=160, null=True, blank=True)
    name_on_bill = models.CharField(max_length=120, null=True, blank=True)
    tariff_category = models.CharField(max_length=60, null=True, blank=True)
    sanctioned_load_kw = models.DecimalField(max_digits=8, decimal_places=3, null=True, blank=True)
    connected_on = models.DateField(null=True, blank=True)
    meter_number_ciphertext = models.BinaryField(null=True, blank=True)
    meter_number_last4 = models.CharField(max_length=4, null=True, blank=True)
    previous_identifier_ciphertext = models.BinaryField(null=True, blank=True)
    previous_identifier_last4 = models.CharField(max_length=4, null=True, blank=True)
    note = models.TextField(default="")

    class Meta:
        db_table = "meter"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(condition=Q(kind__in=["main", "sub"]), name="meter_kind"),
            models.CheckConstraint(
                condition=Q(utility__in=["electricity", "water", "gas", "other"]),
                name="meter_utility",
            ),
        ]


class MeterReading(Base):
    meter = models.ForeignKey(Meter, on_delete=models.PROTECT, related_name="+")
    reading_date = models.DateField()
    value = models.DecimalField(max_digits=14, decimal_places=4)
    photo_document_id = models.UUIDField(null=True, blank=True)
    recorded_by = models.UUIDField()
    supersedes_id = models.UUIDField(null=True, blank=True)
    opening = models.BooleanField(default=False)

    class Meta:
        db_table = "meter_reading"
        base_manager_name = "unscoped"


class MeterChange(Base):
    meter = models.ForeignKey(Meter, on_delete=models.PROTECT, related_name="+")
    changed_on = models.DateField()
    closing_reading = models.DecimalField(max_digits=14, decimal_places=4)
    opening_reading = models.DecimalField(max_digits=14, decimal_places=4)

    class Meta:
        db_table = "meter_change"
        base_manager_name = "unscoped"


class UtilityBillingRun(Base):
    property = models.ForeignKey(ManagedProperty, on_delete=models.PROTECT, related_name="+")
    utility = models.CharField(max_length=20)
    period_start = models.DateField()
    period_end = models.DateField()
    rate = models.DecimalField(max_digits=12, decimal_places=4)
    rate_source = models.CharField(max_length=20)
    lines = models.JSONField(default=list)

    class Meta:
        db_table = "utility_billing_run"
        base_manager_name = "unscoped"


class TenantBill(Base):
    tenancy = models.ForeignKey(Tenancy, on_delete=models.PROTECT, related_name="+")
    number = models.IntegerField(null=True, blank=True)
    period = models.DateField()
    status = models.CharField(max_length=10, default="draft")
    total = _money(default=0)
    issued_on = models.DateField(null=True, blank=True)
    voided_reason = models.TextField(null=True, blank=True)
    currency = models.CharField(max_length=3, default="INR")

    class Meta:
        db_table = "tenant_bill"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["draft", "issued", "void"]), name="bill_status"
            ),
            models.UniqueConstraint(
                fields=["tenant_id", "number"],
                name="bill_number_unique",
                condition=Q(number__isnull=False),
            ),
        ]


class TenantBillLine(Base):
    bill = models.ForeignKey(TenantBill, on_delete=models.PROTECT, related_name="+")
    kind = models.CharField(max_length=15)
    amount = _money()
    description = models.CharField(max_length=200, default="")
    computation = models.TextField(default="")
    source_type = models.CharField(max_length=20, null=True, blank=True)
    source_id = models.UUIDField(null=True, blank=True)
    waived_reason = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "tenant_bill_line"
        base_manager_name = "unscoped"


class Vendor(Base):
    name = models.CharField(max_length=120)
    services = models.JSONField(default=list)
    contact_ciphertext = models.BinaryField(null=True, blank=True)
    contact_last4 = models.CharField(max_length=4, null=True, blank=True)
    identity_document_ids = models.JSONField(default=list)
    active = models.BooleanField(default=True)

    class Meta:
        db_table = "vendor"
        base_manager_name = "unscoped"


class Ticket(Base):
    property = models.ForeignKey(ManagedProperty, on_delete=models.PROTECT, related_name="+")
    unit_id = models.UUIDField(null=True, blank=True)
    issue = models.TextField()
    reporter_person_id = models.UUIDField(null=True, blank=True)
    reported_on = models.DateField()
    priority = models.CharField(max_length=10, default="normal")
    status = models.CharField(max_length=12, default="open")
    vendor = models.ForeignKey(
        Vendor, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    cost_bearer = models.CharField(max_length=10, default="owner")
    photo_document_ids = models.JSONField(default=list)
    done_note = models.TextField(null=True, blank=True)
    history = models.JSONField(default=list)

    class Meta:
        db_table = "ticket"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["open", "approved", "in_progress", "done", "cancelled"]),
                name="ticket_status",
            ),
            models.CheckConstraint(
                condition=Q(priority__in=["low", "normal", "high", "urgent"]),
                name="ticket_priority",
            ),
            models.CheckConstraint(
                condition=Q(cost_bearer__in=["owner", "tenant"]), name="ticket_bearer"
            ),
        ]


class TicketQuote(Base):
    ticket = models.ForeignKey(Ticket, on_delete=models.PROTECT, related_name="+")
    vendor = models.ForeignKey(Vendor, on_delete=models.PROTECT, related_name="+")
    amount = _money()
    document_id = models.UUIDField(null=True, blank=True)
    approved = models.BooleanField(default=False)
    approved_by = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "ticket_quote"
        base_manager_name = "unscoped"


class TicketInvoice(Base):
    ticket = models.ForeignKey(Ticket, on_delete=models.PROTECT, related_name="+")
    amount = _money()
    document_id = models.UUIDField(null=True, blank=True)
    payment_entry_id = models.UUIDField(null=True, blank=True)
    matched_difference = _money(null=True, blank=True)

    class Meta:
        db_table = "ticket_invoice"
        base_manager_name = "unscoped"


class StaffMember(Base):
    name = models.CharField(max_length=120)
    role = models.CharField(max_length=60)
    contact_ciphertext = models.BinaryField(null=True, blank=True)
    contact_last4 = models.CharField(max_length=4, null=True, blank=True)
    id_ciphertext = models.BinaryField(null=True, blank=True)
    id_last4 = models.CharField(max_length=4, null=True, blank=True)
    pay_amount = _money()
    pay_frequency = models.CharField(max_length=10, default="monthly")
    pay_day = models.SmallIntegerField(null=True, blank=True)
    pay_method = models.CharField(max_length=40, default="")
    status = models.CharField(max_length=10, default="active")

    class Meta:
        db_table = "staff_member"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(
                condition=Q(pay_frequency__in=["monthly", "per_visit"]), name="staff_frequency"
            ),
            models.CheckConstraint(
                condition=Q(status__in=["active", "ended"]), name="staff_status"
            ),
        ]


class StaffAssignment(Base):
    staff = models.ForeignKey(StaffMember, on_delete=models.PROTECT, related_name="+")
    property = models.ForeignKey(ManagedProperty, on_delete=models.PROTECT, related_name="+")
    share_percent = models.DecimalField(max_digits=9, decimal_places=6)
    effective_from = models.DateField()

    class Meta:
        db_table = "staff_assignment"
        base_manager_name = "unscoped"


class StaffAdvance(Base):
    staff = models.ForeignKey(StaffMember, on_delete=models.PROTECT, related_name="+")
    amount = _money()
    paid_on = models.DateField()
    entry_id = models.UUIDField(null=True, blank=True)
    recovery_plan = models.JSONField(default=dict)

    class Meta:
        db_table = "staff_advance"
        base_manager_name = "unscoped"
        constraints = [models.CheckConstraint(condition=Q(amount__gt=0), name="advance_positive")]


class StaffAdvanceRecovery(Base):
    advance = models.ForeignKey(StaffAdvance, on_delete=models.PROTECT, related_name="+")
    amount = _money()
    recovered_on = models.DateField()

    class Meta:
        db_table = "staff_advance_recovery"
        base_manager_name = "unscoped"
        constraints = [models.CheckConstraint(condition=Q(amount__gt=0), name="recovery_positive")]


class RentReceipt(Base):
    """A generated rent receipt: immutable, numbered without gaps per household (US9)."""

    tenancy = models.ForeignKey(Tenancy, on_delete=models.PROTECT, related_name="+")
    number = models.IntegerField()
    period_from = models.DateField()
    period_to = models.DateField()
    amount = _money()
    document_id = models.UUIDField()

    class Meta:
        db_table = "rent_receipt"
        base_manager_name = "unscoped"
        constraints = [
            models.UniqueConstraint(fields=["tenant_id", "number"], name="receipt_number_unique")
        ]


class RunningCost(Base):
    """A recurring cost of keeping a property: society maintenance, internet, and so on (025)."""

    property = models.ForeignKey(ManagedProperty, on_delete=models.PROTECT, related_name="+")
    unit_id = models.UUIDField(null=True, blank=True)
    kind = models.CharField(max_length=20)
    provider = models.CharField(max_length=120, default="")
    reference_ciphertext = models.BinaryField(null=True, blank=True)
    reference_last4 = models.CharField(max_length=4, null=True, blank=True)
    monthly_amount = _money(null=True, blank=True)
    payer = models.CharField(max_length=10, default="unknown")
    active = models.BooleanField(default=True)
    note = models.TextField(default="")

    class Meta:
        db_table = "property_running_cost"
        base_manager_name = "unscoped"
        constraints = [
            models.CheckConstraint(
                condition=Q(kind__in=["society", "internet", "other"]), name="running_cost_kind"
            ),
            models.CheckConstraint(
                condition=Q(payer__in=["owner", "tenant", "unknown"]), name="running_cost_payer"
            ),
            models.CheckConstraint(
                condition=Q(monthly_amount__isnull=True) | Q(monthly_amount__gte=0),
                name="running_cost_amount",
            ),
        ]
