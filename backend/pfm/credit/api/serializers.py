"""Input validation for the credit API. Write models reject unknown fields, so a credential-like
field (password, login, PIN, OTP) can never be accepted (FR-004)."""

from __future__ import annotations

from typing import Any

from rest_framework import serializers

BUREAUS = ["cibil", "experian", "equifax", "crif"]
KINDS = ["name", "pan", "dob", "address", "phone", "email", "other_id"]


class Strict(serializers.Serializer):  # type: ignore[type-arg]
    def to_internal_value(self, data: Any) -> Any:
        unknown = set(data) - set(self.fields) if hasattr(data, "keys") else set()
        if unknown:
            raise serializers.ValidationError(
                {name: "This field is not accepted." for name in sorted(unknown)}
            )
        return super().to_internal_value(data)


class ReportCreate(Strict):
    document_id = serializers.UUIDField()
    member_id = serializers.UUIDField()
    bureau = serializers.ChoiceField(BUREAUS, required=False, allow_null=True)


class Reassign(Strict):
    member_id = serializers.UUIDField()


class RevealIn(Strict):
    kinds = serializers.ListField(child=serializers.ChoiceField(KINDS), min_length=1)


class ExternalPreviewIn(Strict):
    destination = serializers.ChoiceField(["assistant_connector", "ai_reading"])


class ExternalSubmitIn(Strict):
    sample_hash = serializers.CharField(max_length=128)


class RecordRef(Strict):
    kind = serializers.ChoiceField(["loan", "credit_card", "credit_line", "financial_account"])
    id = serializers.UUIDField()


class LinkIn(Strict):
    record = RecordRef()
    remember_lender_alias = serializers.BooleanField(default=False)


class DisputeFields(Strict):
    raised_on = serializers.DateField()
    reference = serializers.CharField(
        max_length=120, required=False, allow_null=True, allow_blank=True
    )
    notes = serializers.CharField(
        max_length=2000, required=False, allow_null=True, allow_blank=True
    )


class DisputeCreate(DisputeFields):
    bureau = serializers.ChoiceField(BUREAUS)
    flag_id = serializers.UUIDField(required=False)
    enquiry_id = serializers.UUIDField(required=False)
    report_account_id = serializers.UUIDField(required=False)


class DisputeUpdate(Strict):
    status = serializers.ChoiceField(["open", "resolved", "rejected"], required=False)
    resolved_on = serializers.DateField(required=False)
    reference = serializers.CharField(max_length=120, required=False)
    notes = serializers.CharField(max_length=2000, required=False)
    mark_reviewed = serializers.BooleanField(required=False)


class MarkIn(Strict):
    recognised = serializers.ChoiceField(["recognised", "not_recognised"])


class FlagPatch(Strict):
    state = serializers.ChoiceField(["acknowledged", "dismissed", "open"])
    reason = serializers.CharField(max_length=500, required=False, allow_blank=True)


class SuggestionPatch(Strict):
    state = serializers.ChoiceField(["dismissed", "done", "shown"])


class SettingsUpdate(Strict):
    utilisation_threshold = serializers.CharField(required=False)
    balance_difference_tolerance = serializers.CharField(required=False)
    closed_open_delay_days = serializers.IntegerField(min_value=0, max_value=365, required=False)
    dispute_review_interval_days = serializers.IntegerField(
        min_value=1, max_value=365, required=False
    )
    rule_switches = serializers.DictField(child=serializers.BooleanField(), required=False)
    non_reporting_kinds = serializers.ListField(child=serializers.CharField(), required=False)
    member_refresh_interval_months = serializers.DictField(
        child=serializers.IntegerField(min_value=1, max_value=24), required=False
    )
