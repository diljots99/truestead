"""Append-only transaction tables (data-model.md InvestmentTransaction and friends)."""

from __future__ import annotations

from django.db import models
from django.db.models import F, Q

from pfm.common.ids import uuid7
from pfm.common.tenancy import TenantOwnedModel
from pfm.investments.infrastructure.models.fields import money, price, quantity
from pfm.investments.infrastructure.models.holdings import Holding

TXN_TYPES = [
    "purchase",
    "sip_instalment",
    "redemption",
    "sale",
    "switch_out",
    "switch_in",
    "dividend_payout",
    "dividend_reinvest",
    "interest_credit",
    "contribution_employee",
    "contribution_employer",
    "bonus",
    "split",
    "merger",
    "rights",
    "coupon",
    "maturity",
    "call",
    "distribution_interest",
    "distribution_dividend",
    "distribution_capital_repayment",
    "crypto_transfer_out",
    "crypto_transfer_in",
    "p2p_repayment",
    "p2p_default",
    "p2p_write_off",
    "withdrawal",
    "reversal",
]
UNIT_TYPES = [
    "purchase",
    "sip_instalment",
    "redemption",
    "sale",
    "switch_out",
    "switch_in",
    "bonus",
    "rights",
    "crypto_transfer_out",
    "crypto_transfer_in",
]
CASH_LEG = ("pending_match", "matched", "funded_untracked", "not_applicable")
FACT_STATUS = ("Verified", "Derived", "Inferred", "Unknown")


class InvestmentTransaction(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    holding = models.ForeignKey(Holding, on_delete=models.PROTECT, related_name="transactions")
    type = models.CharField(max_length=32, choices=[(t, t) for t in TXN_TYPES])
    trade_date = models.DateField()
    settle_date = models.DateField(null=True, blank=True)
    sequence = models.IntegerField(default=0)
    quantity = quantity(null=True, blank=True)
    price = price(null=True, blank=True)
    gross_amount = money(null=True, blank=True)
    net_amount = money(null=True, blank=True)
    ratio_num = models.IntegerField(null=True, blank=True)
    ratio_den = models.IntegerField(null=True, blank=True)
    principal_amount = money(null=True, blank=True)
    interest_amount = money(null=True, blank=True)
    fx_rate_id = models.UUIDField(null=True, blank=True)
    origin_date = models.DateField(null=True, blank=True)  # a transfer-in keeps lot dates
    ledger_treatment = models.CharField(max_length=16, default="ledger_started")
    journal_entry_id = models.UUIDField(null=True, blank=True)
    cash_leg_status = models.CharField(
        max_length=20, choices=[(c, c) for c in CASH_LEG], default="not_applicable"
    )
    counterpart_entry_id = models.UUIDField(null=True, blank=True)
    source_document_id = models.UUIDField(null=True, blank=True)
    source_page = models.IntegerField(null=True, blank=True)
    source_row = models.IntegerField(null=True, blank=True)
    natural_key = models.CharField(max_length=80)
    reader_id = models.CharField(max_length=64, null=True, blank=True)
    reader_version = models.CharField(max_length=32, null=True, blank=True)
    import_id = models.UUIDField(null=True, blank=True)
    sip_plan_id = models.UUIDField(null=True, blank=True)
    corporate_action_id = models.UUIDField(null=True, blank=True)
    fact_status = models.CharField(
        max_length=10, choices=[(s, s) for s in FACT_STATUS], default="Inferred"
    )
    reverses = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="reversed_by"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "invest_transaction"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "holding", "natural_key"], name="invest_txn_natural_key"
            ),
            models.CheckConstraint(
                condition=Q(quantity__isnull=True) | Q(quantity__gt=0),
                name="invest_txn_qty_positive",
            ),
            models.CheckConstraint(
                condition=(Q(gross_amount__isnull=True) | Q(gross_amount__gte=0))
                & (Q(net_amount__isnull=True) | Q(net_amount__gte=0)),
                name="invest_txn_amount_not_negative",
            ),
            models.CheckConstraint(
                condition=~Q(type="split") | (Q(ratio_num__gt=0) & Q(ratio_den__gt=0)),
                name="invest_txn_split_ratio",
            ),
            models.CheckConstraint(
                condition=~Q(type__in=UNIT_TYPES) | Q(quantity__isnull=False),
                name="invest_txn_quantity_required",
            ),
            models.CheckConstraint(
                condition=~Q(type__in=["dividend_payout", "coupon", "interest_credit"])
                | Q(quantity__isnull=True),
                name="invest_txn_income_no_quantity",
            ),
            models.CheckConstraint(
                condition=~Q(type="reversal") | Q(reverses__isnull=False),
                name="invest_txn_reversal_target",
            ),
        ]
        indexes = [
            models.Index(fields=["holding", "trade_date", "sequence"], name="invest_txn_order")
        ]


class TransactionCharge(TenantOwnedModel):
    KINDS = [
        "brokerage",
        "exchange_charge",
        "stt",
        "stamp_duty",
        "gst",
        "sebi_fee",
        "exit_load",
        "tds",
        "other",
    ]
    TREATMENTS = ["capitalised", "reduces_proceeds", "tax_paid_in_advance", "expense"]

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    transaction = models.ForeignKey(
        InvestmentTransaction, on_delete=models.PROTECT, related_name="charges"
    )
    kind = models.CharField(max_length=20, choices=[(k, k) for k in KINDS])
    amount = money()
    treatment = models.CharField(max_length=24, choices=[(k, k) for k in TREATMENTS])
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "invest_transaction_charge"
        constraints = [
            models.CheckConstraint(condition=Q(amount__gte=0), name="invest_charge_not_negative")
        ]


class CorporateAction(TenantOwnedModel):
    KINDS = ["split", "bonus", "merger", "name_change", "rights"]

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    instrument_id = models.UUIDField()
    kind = models.CharField(max_length=12, choices=[(k, k) for k in KINDS])
    effective_date = models.DateField()
    ratio_num = models.IntegerField()
    ratio_den = models.IntegerField()
    new_instrument_id = models.UUIDField(null=True, blank=True)
    source_note = models.TextField(default="")
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "invest_corporate_action"
        constraints = [
            models.CheckConstraint(
                condition=Q(ratio_num__gt=0, ratio_den__gt=0), name="invest_action_ratio"
            )
        ]


class LotAllocation(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    sale_transaction = models.ForeignKey(
        InvestmentTransaction, on_delete=models.PROTECT, related_name="allocations"
    )
    acquisition_transaction = models.ForeignKey(
        InvestmentTransaction, on_delete=models.PROTECT, related_name="+"
    )
    acquisition_date = models.DateField()
    units = quantity()
    cost = money()
    proceeds = money()
    realised_gain = money()
    cost_inr = money(null=True, blank=True)
    proceeds_inr = money(null=True, blank=True)
    price_effect_inr = money(null=True, blank=True)
    currency_effect_inr = money(null=True, blank=True)
    holding_period_days = models.IntegerField()
    superseded_by_batch = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "invest_lot_allocation"
        constraints = [
            models.CheckConstraint(
                condition=Q(realised_gain=F("proceeds") - F("cost")), name="invest_alloc_gain"
            )
        ]


class StatedValue(TenantOwnedModel):
    SOURCES = ("statement", "provider", "owner_estimate")

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    holding = models.ForeignKey(Holding, on_delete=models.PROTECT, related_name="stated_values")
    as_of = models.DateField()
    amount = money()
    currency = models.CharField(max_length=3, default="INR")
    source_kind = models.CharField(max_length=16, choices=[(s, s) for s in SOURCES])
    document_id = models.UUIDField(null=True, blank=True)
    basis_note = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64, default="system")

    class Meta:
        db_table = "invest_stated_value"
        constraints = [
            models.CheckConstraint(
                condition=~Q(source_kind="owner_estimate")
                | (Q(basis_note__isnull=False) & ~Q(basis_note="")),
                name="invest_stated_estimate_basis",
            ),
        ]
