"""Request bodies for the cards API. Unknown fields are refused: there is no field for a card
number, CVV or PIN, and one sent by mistake is rejected rather than ignored (FR-028)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal, InvalidOperation
from typing import Any

from rest_framework import serializers

from pfm.common.problems import Problem


class StrictSerializer(serializers.Serializer):  # type: ignore[type-arg]
    def to_internal_value(self, data: Any) -> Any:
        unknown = sorted(set(data) - set(self.fields)) if isinstance(data, dict) else []
        if unknown:
            raise serializers.ValidationError(
                {name: "This field isn't accepted here." for name in unknown}
            )
        return super().to_internal_value(data)


class AmountField(serializers.Field):  # type: ignore[type-arg]
    """{"amount": "450.00", "currency": "INR"}: the amount is text, never a JSON number."""

    default_error_messages = {"invalid": 'Use {{"amount": "450.00", "currency": "INR"}}.'}

    def to_internal_value(self, data: Any) -> Decimal:
        if not isinstance(data, dict) or set(data) - {"amount", "currency"}:
            self.fail("invalid")
        amount = data.get("amount")
        if not isinstance(amount, str) or data.get("currency", "INR") != "INR":
            self.fail("invalid")
        try:
            value = Decimal(amount)
        except InvalidOperation:
            self.fail("invalid")
        if not value.is_finite():
            self.fail("invalid")
        return value


class RateField(serializers.Field):  # type: ignore[type-arg]
    default_error_messages = {"invalid": 'Send the rate as text, for example "3.75".'}

    def to_internal_value(self, data: Any) -> Decimal:
        if not isinstance(data, str):
            self.fail("invalid")
        try:
            value = Decimal(data)
        except InvalidOperation:
            self.fail("invalid")
        if not value.is_finite():
            self.fail("invalid")
        return value


class ProfileIn(StrictSerializer):
    variant = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, max_length=80
    )
    point_value = AmountField(required=False, allow_null=True)


class LimitIn(StrictSerializer):
    effective_from = serializers.DateField()
    limit = AmountField(allow_null=True)


class CycleIn(StrictSerializer):
    effective_from = serializers.DateField()
    statement_day = serializers.IntegerField()
    due_days = serializers.IntegerField()
    monthly_rate = RateField(required=False, allow_null=True)
    gst_rate = RateField(required=False, allow_null=True)
    confirm_proposal = serializers.BooleanField(required=False, default=False)


class ManualBillIn(StrictSerializer):
    statement_date = serializers.DateField()
    due_date = serializers.DateField()
    total_due = AmountField()
    minimum_due = AmountField()
    period_start = serializers.DateField(required=False, allow_null=True)
    period_end = serializers.DateField(required=False, allow_null=True)


class OutsidePaymentIn(StrictSerializer):
    entry_id = serializers.UUIDField()
    treatment = serializers.ChoiceField(choices=["gift", "loan", "other"])
    payer_person_id = serializers.UUIDField(required=False, allow_null=True)
    payer_name = serializers.CharField(required=False, allow_null=True, max_length=120)
    confirmed = serializers.BooleanField(required=False, default=False)


class PlanIn(StrictSerializer):
    principal = AmountField()
    start_date = serializers.DateField()
    annual_rate = RateField(required=False, allow_null=True)
    tenure_months = serializers.IntegerField(required=False, allow_null=True)
    instalment_amount = AmountField(required=False, allow_null=True)
    processing_fee = AmountField(required=False, allow_null=True)
    source_entry_id = serializers.UUIDField(required=False, allow_null=True)


class LineTypeIn(StrictSerializer):
    charge_type = serializers.CharField(max_length=40)


class AddOnIn(StrictSerializer):
    holder_person_id = serializers.UUIDField()
    last4 = serializers.CharField(max_length=4)


class DisputeIn(StrictSerializer):
    entry_id = serializers.UUIDField()
    note = serializers.CharField(required=False, allow_null=True, allow_blank=True)


class DisputeResolveIn(StrictSerializer):
    state = serializers.ChoiceField(choices=["reversed", "rejected"])
    reversal_entry_id = serializers.UUIDField(required=False, allow_null=True)
    note = serializers.CharField(required=False, allow_null=True, allow_blank=True)


class SettingsIn(StrictSerializer):
    utilisation_threshold = RateField()
    default_gst_rate = RateField()


def query_date(raw: str | None, name: str) -> dt.date | None:
    if not raw:
        return None
    try:
        return dt.date.fromisoformat(raw)
    except ValueError as exc:
        raise Problem(f"{name} must be a date like 2026-11-30.") from exc
