"""Input validation for every insurance endpoint. Responses are built by the application layer,
which omits hidden areas and never includes a full number."""

from __future__ import annotations

from typing import Any

from rest_framework import serializers as s

from pfm.insurance.domain.types import (
    AREAS,
    EVENT_KINDS,
    FREQUENCIES,
    POLICY_TYPES,
    PROVIDER_KINDS,
)

MONEY: dict[str, Any] = {"max_digits": 19, "decimal_places": 4}
PERCENT: dict[str, Any] = {"max_digits": 9, "decimal_places": 6}


class Insured(s.Serializer):  # type: ignore[type-arg]
    person_id = s.UUIDField()
    role = s.ChoiceField(
        ["life_insured", "insured_member", "owner_of_asset"], default="insured_member"
    )
    continuity_date = s.DateField(required=False, allow_null=True)


class Nominee(s.Serializer):  # type: ignore[type-arg]
    person_id = s.UUIDField(required=False, allow_null=True)
    display_name = s.CharField(max_length=200)
    relationship = s.CharField(max_length=60, required=False, allow_blank=True)
    share_percent = s.DecimalField(**PERCENT)
    identifier = s.CharField(max_length=40, required=False, allow_blank=True, allow_null=True)


class Rider(s.Serializer):  # type: ignore[type-arg]
    name = s.CharField(max_length=200)
    sum_assured = s.DecimalField(required=False, allow_null=True, **MONEY)
    premium = s.DecimalField(required=False, allow_null=True, **MONEY)
    notes = s.CharField(required=False, allow_blank=True, allow_null=True)


class SubLimit(s.Serializer):  # type: ignore[type-arg]
    label = s.CharField(max_length=200)  # type: ignore[assignment]
    amount = s.DecimalField(required=False, allow_null=True, **MONEY)
    percent = s.DecimalField(required=False, allow_null=True, **PERCENT)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if (attrs.get("amount") is None) == (attrs.get("percent") is None):
            raise s.ValidationError("Give either an amount or a percent, not both.")
        return attrs


class Waiting(s.Serializer):  # type: ignore[type-arg]
    person_id = s.UUIDField(required=False, allow_null=True)
    kind = s.ChoiceField(["initial", "pre_existing", "specific_illness", "maternity", "other"])
    label = s.CharField(max_length=200, required=False, allow_blank=True, allow_null=True)  # type: ignore[assignment]
    duration_value = s.IntegerField(min_value=1)
    duration_unit = s.ChoiceField(["days", "months", "years"])


class AssetLink(s.Serializer):  # type: ignore[type-arg]
    asset_id = s.UUIDField(required=False, allow_null=True)
    asset_label = s.CharField(max_length=200, required=False, allow_null=True)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if not attrs.get("asset_id") and not attrs.get("asset_label"):
            raise s.ValidationError("Name the asset or choose it from the register.")
        return attrs


class PremiumIn(s.Serializer):  # type: ignore[type-arg]
    amount = s.DecimalField(min_value=0, **MONEY)
    frequency = s.ChoiceField(FREQUENCIES)
    first_due_date = s.DateField()
    default_payer_person_id = s.UUIDField(required=False, allow_null=True)
    payee_hint = s.CharField(max_length=200, required=False, allow_null=True, allow_blank=True)
    change_reason = s.CharField(required=False, allow_null=True, allow_blank=True)
    currency = s.CharField(max_length=3, required=False, default="INR")


class PolicyFields(s.Serializer):  # type: ignore[type-arg]
    provider_kind = s.ChoiceField(PROVIDER_KINDS, required=False)
    condition_text = s.CharField(required=False, allow_null=True, allow_blank=True)
    insurer_name = s.CharField(max_length=200, required=False)
    plan_name = s.CharField(max_length=200, required=False, allow_null=True, allow_blank=True)
    number = s.CharField(max_length=40, required=False, allow_null=True, allow_blank=True)
    proposer_person_id = s.UUIDField(required=False)
    original_start_date = s.DateField(required=False)
    term_start_date = s.DateField(required=False, allow_null=True)
    term_end_date = s.DateField(required=False, allow_null=True)
    renewal_date = s.DateField(required=False, allow_null=True)
    policy_term_years = s.IntegerField(required=False, allow_null=True, min_value=1)
    premium_paying_term_years = s.IntegerField(required=False, allow_null=True, min_value=1)
    sum_assured = s.DecimalField(required=False, allow_null=True, **MONEY)
    deductible = s.DecimalField(required=False, allow_null=True, **MONEY)
    co_pay_percent = s.DecimalField(required=False, allow_null=True, **PERCENT)
    room_rent_limit_text = s.CharField(required=False, allow_null=True, allow_blank=True)
    no_claim_bonus_percent = s.DecimalField(required=False, allow_null=True, **PERCENT)
    no_claim_bonus_amount = s.DecimalField(required=False, allow_null=True, **MONEY)
    exclusions_text = s.CharField(required=False, allow_null=True, allow_blank=True)
    grace_period_days = s.IntegerField(required=False, allow_null=True, min_value=0)
    illustrated_maturity_amount = s.DecimalField(required=False, allow_null=True, **MONEY)
    illustrated_maturity_date = s.DateField(required=False, allow_null=True)
    notes = s.CharField(required=False, allow_null=True, allow_blank=True)
    insured = Insured(many=True, required=False)
    nominees = Nominee(many=True, required=False)
    riders = Rider(many=True, required=False)
    sub_limits = SubLimit(many=True, required=False)
    waiting_periods = Waiting(many=True, required=False)
    assets = AssetLink(many=True, required=False)
    document_ids = s.ListField(child=s.UUIDField(), required=False)
    premium = PremiumIn(required=False, allow_null=True)


class PolicyCreate(PolicyFields):
    policy_type = s.ChoiceField(POLICY_TYPES)
    insurer_name = s.CharField(max_length=200)
    proposer_person_id = s.UUIDField()
    original_start_date = s.DateField()


class PolicyUpdate(PolicyFields):
    pass


class Reason(s.Serializer):  # type: ignore[type-arg]
    reason = s.CharField(min_length=1)


class MatchIn(s.Serializer):  # type: ignore[type-arg]
    entry_id = s.UUIDField()
    amount = s.DecimalField(required=False, allow_null=True, min_value=0, **MONEY)
    payer_person_id = s.UUIDField(required=False, allow_null=True)


class DuePatch(s.Serializer):  # type: ignore[type-arg]
    skipped_reason = s.CharField(allow_null=True, allow_blank=True)


class EventIn(s.Serializer):  # type: ignore[type-arg]
    kind = s.ChoiceField(EVENT_KINDS)
    occurred_on = s.DateField()
    amount = s.DecimalField(required=False, allow_null=True, min_value=0, **MONEY)
    entry_id = s.UUIDField(required=False, allow_null=True)
    notice_document_id = s.UUIDField(required=False, allow_null=True)
    confirmed_by_statement = s.BooleanField(required=False, default=False)
    notes = s.CharField(required=False, allow_null=True, allow_blank=True)


class RenewalIn(PolicyFields):
    pass


class ValueIn(s.Serializer):  # type: ignore[type-arg]
    value_kind = s.ChoiceField(["surrender", "fund"])
    amount = s.DecimalField(min_value=0, **MONEY)
    as_of_date = s.DateField()
    source = s.ChoiceField(["annual_statement", "notice", "owner_entry"], default="owner_entry")  # type: ignore[assignment]
    document_id = s.UUIDField(required=False, allow_null=True)


class ExpenseLink(s.Serializer):  # type: ignore[type-arg]
    entry_id = s.UUIDField()
    amount = s.DecimalField(min_value=0, **MONEY)


class ClaimIn(s.Serializer):  # type: ignore[type-arg]
    policy_id = s.UUIDField()
    person_id = s.UUIDField(required=False, allow_null=True)
    asset_id = s.UUIDField(required=False, allow_null=True)
    event_date = s.DateField()
    claim_kind = s.ChoiceField(["cashless", "reimbursement"])
    provider_name = s.CharField(max_length=200, required=False, allow_null=True, allow_blank=True)
    claimed_amount = s.DecimalField(min_value=0, **MONEY)
    insurer_paid_amount = s.DecimalField(required=False, allow_null=True, min_value=0, **MONEY)
    claim_reference = s.CharField(max_length=40, required=False, allow_null=True, allow_blank=True)
    expense_links = ExpenseLink(many=True, required=False)


class ClaimEventIn(s.Serializer):  # type: ignore[type-arg]
    kind = s.ChoiceField(["filed", "queried", "approved", "settled", "rejected", "closed"])
    occurred_on = s.DateField()
    amount = s.DecimalField(required=False, allow_null=True, min_value=0, **MONEY)
    deduction_reason = s.CharField(required=False, allow_null=True, allow_blank=True)
    settlement_entry_id = s.UUIDField(required=False, allow_null=True)
    document_id = s.UUIDField(required=False, allow_null=True)


class RuleUpdate(s.Serializer):  # type: ignore[type-arg]
    label = s.CharField(max_length=300, required=False)  # type: ignore[assignment]
    min_value = s.DecimalField(required=False, **MONEY)
    max_value = s.DecimalField(required=False, **MONEY)
    active = s.BooleanField(required=False)


class TargetIn(s.Serializer):  # type: ignore[type-arg]
    cover_type = s.ChoiceField(["life", "health", "critical_illness", "personal_accident"])
    scope = s.ChoiceField(["person", "family"])
    person_id = s.UUIDField(required=False, allow_null=True)
    basis = s.ChoiceField(
        [
            "income_multiple",
            "income_multiple_plus_loans",
            "fixed_amount_per_family",
            "fixed_amount_per_person",
            "fixed_amount",
        ],
        required=False,
    )
    parameter = s.DecimalField(min_value=0, **MONEY)
    rule_id = s.UUIDField(required=False, allow_null=True)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if not attrs.get("rule_id") and not attrs.get("basis"):
            raise s.ValidationError(
                "Choose how the target is worked out, or adopt a rule of thumb."
            )
        return attrs


class GrantArea(s.Serializer):  # type: ignore[type-arg]
    policy_id = s.UUIDField()
    area = s.ChoiceField(AREAS)
    access = s.ChoiceField(["read", "read_write"], default="read")


class GrantIn(s.Serializer):  # type: ignore[type-arg]
    grantee_person_id = s.UUIDField()
    areas = GrantArea(many=True)
    expires_at = s.DateTimeField(required=False, allow_null=True)


class GrantPatch(s.Serializer):  # type: ignore[type-arg]
    areas = GrantArea(many=True, required=False)
    expires_at = s.DateTimeField(required=False, allow_null=True)


class SuggestionIn(s.Serializer):  # type: ignore[type-arg]
    document_id = s.UUIDField()
    document_kind = s.ChoiceField(
        ["policy_schedule", "premium_notice", "renewal_notice", "yearly_statement"]
    )
    policy_id = s.UUIDField(required=False, allow_null=True)


class CheckupIn(s.Serializer):  # type: ignore[type-arg]
    person_id = s.UUIDField()
    policy_id = s.UUIDField(required=False, allow_null=True)
    checkup_date = s.DateField()
    amount = s.DecimalField(min_value=0, **MONEY)
    payer_person_id = s.UUIDField()
    entry_id = s.UUIDField(required=False, allow_null=True)


class SettingsIn(s.Serializer):  # type: ignore[type-arg]
    renewal_reminder_days = s.ListField(
        child=s.IntegerField(min_value=1, max_value=365), required=False
    )
    urgent_days_before_grace_end = s.IntegerField(required=False, min_value=1, max_value=60)
    stale_value_months = s.IntegerField(required=False, min_value=1, max_value=60)
    match_tolerance_amount = s.DecimalField(required=False, min_value=0, **MONEY)
    match_window_days = s.IntegerField(required=False, min_value=0, max_value=60)
    share_coverage_view_with_members = s.BooleanField(required=False)
    default_grace_days_by_type = s.DictField(child=s.IntegerField(min_value=0), required=False)
