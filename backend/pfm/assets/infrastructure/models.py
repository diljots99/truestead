"""Asset tables (data-model.md). No table stores a live value or balance: cost is the sum of the
purchase links, and current value, coverage and visits remaining are computed on read. Money is
NUMERIC(19,4); serial and registration numbers are encrypted with a blind index."""

from __future__ import annotations

from typing import Any

from django.db import models
from django.db.models import F, Q

from pfm.common.ids import uuid7
from pfm.common.tenancy import TenantOwnedModel


def money(**options: Any) -> models.DecimalField[Any, Any]:
    return models.DecimalField(max_digits=19, decimal_places=4, **options)


def pct(**options: Any) -> models.DecimalField[Any, Any]:
    return models.DecimalField(max_digits=7, decimal_places=4, **options)


class Base(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        abstract = True


class AssetSettings(Base):
    capitalisation_threshold = money(default=10000)
    durable_category_ids = models.JSONField(default=list)
    warranty_lead_days = models.IntegerField(default=30)
    amc_lead_days = models.IntegerField(default=15)
    expiry_lead_days = models.IntegerField(default=15)
    expiring_window_days = models.IntegerField(default=60)
    valuation_stale_months = models.IntegerField(default=12)
    categories_resolved = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "asset_settings"
        constraints = [
            models.UniqueConstraint(fields=["tenant_id"], name="asset_settings_one"),
            models.CheckConstraint(
                condition=Q(capitalisation_threshold__gt=0), name="asset_threshold_positive"
            ),
        ]


class DepreciationOverride(Base):
    category = models.CharField(max_length=16)
    rate_pct = pct()

    class Meta:
        db_table = "asset_depreciation_override"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "category"], name="asset_depreciation_category"
            ),
            models.CheckConstraint(
                condition=Q(rate_pct__gte=0, rate_pct__lt=100) & ~Q(category="property"),
                name="asset_depreciation_range",
            ),
        ]


class Asset(Base):
    class Category(models.TextChoices):
        ELECTRONICS = "electronics"
        APPLIANCE = "appliance"
        FURNITURE = "furniture"
        VEHICLE = "vehicle"
        PROPERTY = "property"
        OTHER = "other"

    class CostSource(models.TextChoices):
        PURCHASE = "purchase_transaction"
        OWNER = "owner_entered"
        LOAN = "loan_disbursal"

    class State(models.TextChoices):
        ACTIVE = "active"
        CLOSING = "closing"
        CLOSED = "closed"

    category = models.CharField(max_length=16, choices=Category.choices)
    name = models.TextField()
    brand = models.TextField(null=True, blank=True)
    model = models.TextField(null=True, blank=True)
    serial_number_enc = models.BinaryField(null=True, blank=True)
    serial_last4 = models.CharField(max_length=4, null=True, blank=True)
    serial_blind_index = models.BinaryField(null=True, blank=True)
    purchase_date = models.DateField(null=True, blank=True)
    seller = models.TextField(null=True, blank=True)
    location_note = models.TextField(null=True, blank=True)
    capitalised = models.BooleanField(default=False)
    ledger_account_id = models.UUIDField(null=True, blank=True)
    cost_source = models.CharField(max_length=24, choices=CostSource.choices, null=True, blank=True)
    state = models.CharField(max_length=8, choices=State.choices, default=State.ACTIVE)
    acquired_for_person_id = models.UUIDField(null=True, blank=True)
    replaced_by_asset_id = models.UUIDField(null=True, blank=True)
    notes = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "asset"
        constraints = [
            models.CheckConstraint(
                condition=Q(capitalised=False, ledger_account_id__isnull=True)
                | Q(capitalised=True, ledger_account_id__isnull=False),
                name="asset_account_iff_capitalised",
            ),
        ]


class AssetHoldingVersion(Base):
    asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="holding_versions")
    effective_from = models.DateField()

    class Meta:
        db_table = "asset_holding_version"


class AssetHoldingShare(Base):
    version = models.ForeignKey(
        AssetHoldingVersion, on_delete=models.PROTECT, related_name="shares"
    )
    person_id = models.UUIDField()
    legal_pct = pct()
    responsibility_pct = pct()

    class Meta:
        db_table = "asset_holding_share"
        constraints = [
            models.UniqueConstraint(fields=["version", "person_id"], name="asset_share_person")
        ]


class AssetPurchaseLink(Base):
    class Kind(models.TextChoices):
        RECLASSIFICATION = "reclassification"
        OPENING = "opening_balance"
        LOAN_CLEARING = "loan_clearing"
        REVERSAL = "reversal"

    asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="purchase_links")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    source_line_id = models.UUIDField(null=True, blank=True)
    source_entry_id = models.UUIDField(null=True, blank=True)
    posting_entry_id = models.UUIDField()
    amount = money()
    reverses_link_id = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "asset_purchase_link"
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="asset_link_positive")
        ]
        indexes = [models.Index(fields=["tenant_id", "source_line_id"], name="asset_link_line")]


class AssetCostComponent(Base):
    asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="components")
    kind = models.CharField(max_length=16)
    amount = money()
    note = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "asset_cost_component"
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="asset_component_positive")
        ]


class AssetFunding(Base):
    asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="fundings")
    kind = models.CharField(max_length=8)  # loan | card_emi
    external_id = models.UUIDField()

    class Meta:
        db_table = "asset_funding"
        constraints = [
            models.UniqueConstraint(fields=["asset", "kind", "external_id"], name="asset_funding_u")
        ]


class AssetSuggestion(Base):
    line_id = models.UUIDField()
    entry_id = models.UUIDField()
    amount = money()
    entry_date = models.DateField()
    merchant_text = models.TextField(default="")
    reason = models.CharField(max_length=24)
    state = models.CharField(max_length=10, default="open")  # open|accepted|dismissed|stale
    asset_id = models.UUIDField(null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "asset_suggestion"
        constraints = [
            models.UniqueConstraint(fields=["tenant_id", "line_id"], name="asset_suggestion_line")
        ]


class AssetCover(Base):
    asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="covers")
    kind = models.CharField(max_length=24)
    provider = models.TextField()
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    coverage_notes = models.TextField(null=True, blank=True)
    claim_contact = models.TextField(null=True, blank=True)
    cost = money(null=True, blank=True)
    visits_included = models.IntegerField(null=True, blank=True)
    renewal_cost = money(null=True, blank=True)
    reminder_lead_days = models.IntegerField(null=True, blank=True)
    renewed_by_cover_id = models.UUIDField(null=True, blank=True)
    state = models.CharField(max_length=10, default="active")

    class Meta:
        db_table = "asset_cover"
        constraints = [
            models.CheckConstraint(
                condition=Q(end_date__isnull=True) | Q(end_date__gte=F("start_date")),
                name="asset_cover_dates",
            ),
            models.CheckConstraint(
                condition=Q(kind="amc")
                | (Q(visits_included__isnull=True) & Q(renewal_cost__isnull=True)),
                name="asset_cover_amc_only",
            ),
        ]


class AssetCoverPayment(Base):
    cover = models.ForeignKey(AssetCover, on_delete=models.PROTECT, related_name="payments")
    entry_id = models.UUIDField()
    line_id = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "asset_cover_payment"
        constraints = [
            models.UniqueConstraint(fields=["cover", "entry_id"], name="asset_cover_payment_u")
        ]


class AssetClaim(Base):
    asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="claims")
    cover = models.ForeignKey(AssetCover, null=True, blank=True, on_delete=models.PROTECT)
    claim_date = models.DateField()
    issue = models.TextField()
    reference = models.TextField(null=True, blank=True)
    status = models.CharField(max_length=10, default="open")
    cost_borne = money(null=True, blank=True)
    cost_entry_id = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "asset_claim"


class AssetClaimEvent(Base):
    claim = models.ForeignKey(AssetClaim, on_delete=models.PROTECT, related_name="events")
    status = models.CharField(max_length=10)
    note = models.TextField(null=True, blank=True)
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "asset_claim_event"


class AmcVisit(Base):
    cover = models.ForeignKey(AssetCover, on_delete=models.PROTECT, related_name="visits")
    visit_date = models.DateField()
    note = models.TextField(null=True, blank=True)
    cost_entry_id = models.UUIDField(null=True, blank=True)
    status = models.CharField(max_length=10, default="done")

    class Meta:
        db_table = "asset_amc_visit"


class AssetValuationProposal(Base):
    asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="proposals")
    proposed_value = money()
    method_note = models.TextField()
    source = models.TextField()
    source_date = models.DateField()
    submitted_by_principal = models.CharField(max_length=64)
    state = models.CharField(max_length=10, default="pending")
    decided_by = models.UUIDField(null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "asset_valuation_proposal"
        constraints = [
            models.CheckConstraint(condition=Q(proposed_value__gte=0), name="asset_proposal_value")
        ]


class AssetValuation(Base):
    asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="valuations")
    value = money()
    currency = models.CharField(max_length=3, default="INR")
    method = models.CharField(max_length=24)
    source = models.TextField()
    value_date = models.DateField()
    status = models.CharField(max_length=10, default="Inferred")
    proposal_id = models.UUIDField(null=True, blank=True)
    document_id = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "asset_valuation"
        constraints = [models.CheckConstraint(condition=Q(value__gte=0), name="asset_value_nonneg")]


class VehicleDetails(Base):
    asset = models.OneToOneField(Asset, on_delete=models.PROTECT, related_name="vehicle")
    registration_enc = models.BinaryField(null=True, blank=True)
    registration_last4 = models.CharField(max_length=4, null=True, blank=True)
    registration_blind_index = models.BinaryField(null=True, blank=True)
    registration_state_code = models.CharField(max_length=2, null=True, blank=True)
    fuel_type = models.CharField(max_length=10, default="other")
    variant = models.TextField(null=True, blank=True)
    manufacture_year = models.IntegerField(null=True, blank=True)
    odometer_km = models.IntegerField(null=True, blank=True)
    odometer_date = models.DateField(null=True, blank=True)
    insurance_policy_id = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "asset_vehicle"


class PropertyDetails(Base):
    asset = models.OneToOneField(Asset, on_delete=models.PROTECT, related_name="property_details")
    property_type = models.CharField(max_length=14, default="other")
    address_sealed = models.BinaryField(null=True, blank=True)
    city = models.TextField(null=True, blank=True)
    locality = models.TextField(null=True, blank=True)
    pin_code = models.TextField(null=True, blank=True)
    area_sqft = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    insurance_policy_id = models.UUIDField(null=True, blank=True)
    # The owner's registry, khasra or survey reference and property tax reference (sealed).
    registry_ref_sealed = models.BinaryField(null=True, blank=True)
    tax_ref_sealed = models.BinaryField(null=True, blank=True)
    tax_ref_last4 = models.CharField(max_length=4, null=True, blank=True)
    # People in possession (who lives or works there), as Person ids.
    possession_person_ids = models.JSONField(default=list)

    class Meta:
        db_table = "asset_property"


class AssetExpiry(Base):
    asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="expiries")
    kind = models.CharField(max_length=14)
    due_date = models.DateField()
    reminder_lead_days = models.IntegerField(null=True, blank=True)
    supersedes_id = models.UUIDField(null=True, blank=True)
    document_id = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "asset_expiry"


class AssetDisposal(Base):
    asset = models.OneToOneField(Asset, on_delete=models.PROTECT, related_name="disposal")
    type = models.CharField(max_length=12)
    disposal_date = models.DateField()
    state = models.CharField(max_length=16)  # pending_proceeds | completed | reversed
    proceeds = money(null=True, blank=True)
    proceeds_entry_id = models.UUIDField(null=True, blank=True)
    proceeds_line_id = models.UUIDField(null=True, blank=True)
    recipient_person_id = models.UUIDField(null=True, blank=True)
    recipient_text = models.TextField(null=True, blank=True)
    replacement_asset_id = models.UUIDField(null=True, blank=True)
    carried_value = money(null=True, blank=True)
    carried_value_method = models.CharField(max_length=24, null=True, blank=True)
    carried_value_date = models.DateField(null=True, blank=True)
    ledger_result = money(default=0)
    gain_loss = money(null=True, blank=True)
    closing_entry_id = models.UUIDField(null=True, blank=True)
    reclass_entry_id = models.UUIDField(null=True, blank=True)
    insurance_claim_note = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "asset_disposal"
