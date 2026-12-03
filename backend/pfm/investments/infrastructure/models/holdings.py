"""Tenant tables for holdings, shares and instrument versions (data-model.md)."""

from __future__ import annotations

from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower

from pfm.common.ids import uuid7
from pfm.common.tenancy import TenantOwnedModel
from pfm.investments.infrastructure.models.fields import pct

HOLDING_KINDS = [
    "mutual_fund",
    "stock",
    "etf",
    "sgb",
    "physical_metal",
    "digital_metal",
    "epf",
    "ppf",
    "nps",
    "bond",
    "reit_invit",
    "crypto",
    "foreign_stock_etf",
    "p2p",
    "post_office",
    "unlisted_share",
    "other_manual",
]
CUSTOM_KINDS = [
    "unlisted_share",
    "p2p_loan",
    "invoice_discounting",
    "post_office_scheme",
    "other_manual",
]


def _choices(values: list[str]) -> list[tuple[str, str]]:
    return [(v, v) for v in values]


class CustomInstrument(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    kind = models.CharField(max_length=24, choices=_choices(CUSTOM_KINDS))
    name = models.TextField()
    currency = models.CharField(max_length=3, default="INR")
    terms = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "invest_custom_instrument"
        constraints = [
            models.UniqueConstraint(
                "tenant_id", Lower("name"), name="invest_custom_instrument_name"
            )
        ]


class Holding(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    kind = models.CharField(max_length=24, choices=_choices(HOLDING_KINDS))
    instrument_id = models.UUIDField(null=True, blank=True)  # FK to invest_instrument by SQL
    custom_instrument = models.ForeignKey(
        CustomInstrument, null=True, blank=True, on_delete=models.PROTECT
    )
    display_name = models.TextField()
    currency = models.CharField(max_length=3, default="INR")
    ledger_account_id = models.UUIDField()
    account_ref_ciphertext = models.BinaryField(null=True, blank=True)
    account_ref_last4 = models.CharField(max_length=4, null=True, blank=True)
    account_ref_blind_index = models.CharField(max_length=64, null=True, blank=True)
    account_ref_key_version = models.SmallIntegerField(null=True, blank=True)
    account_ref_kind = models.CharField(max_length=20, null=True, blank=True)
    tier = models.CharField(max_length=5, null=True, blank=True)
    state = models.CharField(max_length=8, default="active")
    foreign_asset = models.BooleanField(default=False)
    ledger_treatment = models.CharField(max_length=16, default="ledger_started")
    successor_holding = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="predecessors"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "invest_holding"
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(
                        kind="physical_metal",
                        instrument_id__isnull=True,
                        custom_instrument__isnull=True,
                    )
                    | (
                        ~Q(kind="physical_metal")
                        & (
                            (Q(instrument_id__isnull=False) & Q(custom_instrument__isnull=True))
                            | (Q(instrument_id__isnull=True) & Q(custom_instrument__isnull=False))
                        )
                    )
                ),
                name="invest_holding_instrument_one",
            ),
            models.CheckConstraint(
                condition=Q(state__in=["active", "closed"]), name="invest_holding_state"
            ),
            models.CheckConstraint(
                condition=Q(tier__isnull=True) | Q(tier__in=["tier1", "tier2"]),
                name="invest_holding_tier",
            ),
            models.UniqueConstraint(
                fields=["tenant_id", "account_ref_blind_index", "instrument_id"],
                condition=Q(account_ref_blind_index__isnull=False),
                name="invest_holding_folio_scheme",
            ),
        ]


class HoldingInstrumentVersion(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    holding = models.ForeignKey(
        Holding, on_delete=models.PROTECT, related_name="instrument_versions"
    )
    instrument_id = models.UUIDField()
    effective_from = models.DateField()
    reason = models.TextField(default="")
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "invest_holding_instrument_version"


class InvestmentHolderShare(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    holding = models.ForeignKey(Holding, on_delete=models.PROTECT, related_name="shares")
    effective_from = models.DateField()
    person_id = models.UUIDField()
    legal_pct = pct()
    responsibility_pct = pct()
    reason = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "invest_holder_share"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "holding", "effective_from", "person_id"],
                name="invest_holder_share_key",
            ),
            models.CheckConstraint(
                condition=Q(legal_pct__gte=0, legal_pct__lte=100)
                & Q(responsibility_pct__gte=0, responsibility_pct__lte=100),
                name="invest_holder_share_range",
            ),
        ]


class InvestmentKeyring(TenantOwnedModel):
    """A household's identifier keys by version, stored only wrapped. Rows are added only."""

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    version = models.IntegerField()
    wrapped_data_key = models.BinaryField()
    wrapped_index_key = models.BinaryField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "invest_keyring"
        constraints = [
            models.UniqueConstraint(fields=["tenant_id", "version"], name="invest_keyring_version")
        ]
