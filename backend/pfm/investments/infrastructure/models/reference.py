"""Shared reference data: not tenant-owned, read-only to the application role (data-model.md)."""

from __future__ import annotations

from django.db import models

from pfm.common.ids import uuid7
from pfm.investments.infrastructure.models.fields import price, rate


class Instrument(models.Model):
    KINDS = [
        "mf_scheme",
        "stock",
        "etf",
        "reit",
        "invit",
        "sgb_series",
        "nps_scheme",
        "bond",
        "foreign_stock",
        "foreign_etf",
        "crypto_asset",
        "bullion_rate_basis",
    ]
    IDENTIFIER_TYPES = [
        "isin",
        "amfi_code",
        "nse_symbol",
        "bse_code",
        "nps_scheme_code",
        "ticker",
        "crypto_symbol",
    ]

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    kind = models.CharField(max_length=24, choices=[(k, k) for k in KINDS])
    identifier_type = models.CharField(max_length=20, choices=[(k, k) for k in IDENTIFIER_TYPES])
    identifier = models.CharField(max_length=64)
    name = models.TextField()
    official_category = models.TextField(null=True, blank=True)
    currency = models.CharField(max_length=3, default="INR")
    exchange = models.CharField(max_length=16, null=True, blank=True)
    quantity_decimals = models.SmallIntegerField(default=3)
    face_value = price(null=True, blank=True)
    issue_price = price(null=True, blank=True)
    issue_date = models.DateField(null=True, blank=True)
    maturity_date = models.DateField(null=True, blank=True)
    interest_rate_pct = rate(null=True, blank=True)
    coupon_frequency = models.CharField(max_length=12, null=True, blank=True)
    active = models.BooleanField(default=True)
    dataset_version = models.CharField(max_length=32, default="instruments_v1")

    class Meta:
        db_table = "invest_instrument"
        constraints = [
            models.UniqueConstraint(
                fields=["identifier_type", "identifier"], name="invest_instrument_identifier"
            )
        ]


class PublishedPrice(models.Model):
    SOURCES = ["amfi", "nse", "bse", "nps_trust", "foreign_exchange_file", "crypto_exchange"]

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    instrument = models.ForeignKey(Instrument, on_delete=models.PROTECT, related_name="prices")
    price_date = models.DateField()
    price = price()
    currency = models.CharField(max_length=3, default="INR")
    source = models.CharField(max_length=24, choices=[(s, s) for s in SOURCES])
    price_timestamp = models.DateTimeField(null=True, blank=True)
    source_payload_ref = models.TextField(default="")
    fetched_at = models.DateTimeField()
    superseded_by = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="supersedes"
    )
    quarantined = models.BooleanField(default=False)

    class Meta:
        db_table = "invest_published_price"
        constraints = [
            models.CheckConstraint(condition=models.Q(price__gt=0), name="invest_price_positive"),
            models.UniqueConstraint(
                fields=["instrument", "price_date", "source"],
                condition=models.Q(superseded_by__isnull=True),
                name="invest_price_current",
            ),
        ]
        indexes = [models.Index(fields=["instrument", "-price_date"], name="invest_price_lookup")]


class BullionRate(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    metal = models.CharField(max_length=8, choices=[("gold", "gold"), ("silver", "silver")])
    purity = models.CharField(max_length=4)
    rate_date = models.DateField()
    per_gram = price()
    source = models.CharField(max_length=32)
    source_payload_ref = models.TextField(default="")
    fetched_at = models.DateTimeField()
    superseded_by = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="supersedes"
    )
    quarantined = models.BooleanField(default=False)
    derived_from_purity = models.CharField(max_length=4, null=True, blank=True)

    class Meta:
        db_table = "invest_bullion_rate"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(per_gram__gt=0), name="invest_bullion_positive"
            ),
            models.UniqueConstraint(
                fields=["metal", "purity", "rate_date", "source"],
                condition=models.Q(superseded_by__isnull=True),
                name="invest_bullion_current",
            ),
        ]


class AssetClassMap(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    official_category = models.TextField()
    asset_class = models.CharField(max_length=16)
    dataset_version = models.CharField(max_length=32, default="asset_class_map_v1")

    class Meta:
        db_table = "invest_asset_class_map"
        constraints = [
            models.UniqueConstraint(
                fields=["official_category", "dataset_version"], name="invest_class_map_key"
            )
        ]


class PurityFactor(models.Model):
    purity = models.CharField(max_length=4, primary_key=True)
    factor = rate()
    source = models.TextField(default="")

    class Meta:
        db_table = "invest_purity_factor"


class PostOfficeRule(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    scheme_code = models.CharField(max_length=16)
    version = models.CharField(max_length=16)
    compounding = models.CharField(max_length=8)
    rates = models.JSONField(default=list)  # [{"from": "2024-04-01", "rate_pct": "7.7"}]

    class Meta:
        db_table = "invest_post_office_rule"
        constraints = [
            models.UniqueConstraint(fields=["scheme_code", "version"], name="invest_po_rule_key")
        ]


class BusinessCalendar(models.Model):
    day = models.DateField(primary_key=True)
    is_working_day = models.BooleanField()
    source = models.TextField(default="")
    loaded_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "invest_business_calendar"
