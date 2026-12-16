"""Request shapes (the OpenAPI contract). Values are validated for shape here and converted by
`application.parse`, so the API and the assistant share one set of rules."""

from __future__ import annotations

from rest_framework import serializers

from pfm.obligations.application.dto import KINDS, PAYMENT_METHODS
from pfm.obligations.application.payments import METHODS
from pfm.obligations.domain.schedule import KINDS as SCHEDULES


class MoneyIn(serializers.Serializer):  # type: ignore[type-arg]
    amount = serializers.CharField()
    currency = serializers.CharField(default="INR", max_length=3)


class TermsIn(serializers.Serializer):  # type: ignore[type-arg]
    effective_from = serializers.DateField(required=False)
    amount = MoneyIn(required=False, allow_null=True)
    estimate = MoneyIn(required=False, allow_null=True)
    amount_is_fixed = serializers.BooleanField(required=False)
    schedule_kind = serializers.ChoiceField(choices=SCHEDULES)
    interval_n = serializers.IntegerField(
        required=False, allow_null=True, min_value=1, max_value=60
    )
    anchor_date = serializers.DateField()
    paying_account_id = serializers.UUIDField(required=False, allow_null=True)
    payment_method = serializers.ChoiceField(choices=PAYMENT_METHODS)
    responsible_person_id = serializers.UUIDField()
    reminder_offsets = serializers.ListField(
        child=serializers.IntegerField(min_value=0, max_value=60), required=False, allow_null=True
    )


class LinkedIn(serializers.Serializer):  # type: ignore[type-arg]
    type = serializers.CharField()
    id = serializers.UUIDField()


class ObligationCreateIn(serializers.Serializer):  # type: ignore[type-arg]
    kind = serializers.ChoiceField(choices=KINDS)
    payee_label = serializers.CharField(min_length=1)
    payee_counterparty = serializers.CharField(required=False)
    category_id = serializers.UUIDField(required=False)
    linked = LinkedIn(required=False)
    property_label = serializers.CharField(required=False)
    notify_owner_when_overdue = serializers.BooleanField(default=True)
    confirm_duplicate = serializers.BooleanField(default=False)
    watched_sender = serializers.CharField(required=False)
    consumer_number = serializers.CharField(required=False, write_only=True)
    terms = TermsIn()


class ObligationUpdateIn(serializers.Serializer):  # type: ignore[type-arg]
    payee_label = serializers.CharField(required=False)
    category_id = serializers.UUIDField(required=False)
    property_label = serializers.CharField(required=False)
    notify_owner_when_overdue = serializers.BooleanField(required=False)
    watched_sender = serializers.CharField(required=False)
    consumer_number = serializers.CharField(required=False, write_only=True)
    new_terms = TermsIn(required=False)


class EndIn(serializers.Serializer):  # type: ignore[type-arg]
    ended_on = serializers.DateField()


class WaiveIn(serializers.Serializer):  # type: ignore[type-arg]
    outcome = serializers.ChoiceField(choices=["waived", "cancelled"])
    reason = serializers.CharField(min_length=1)


class ComponentIn(serializers.Serializer):  # type: ignore[type-arg]
    label = serializers.CharField()  # type: ignore[assignment]
    amount = MoneyIn()
    kind = serializers.ChoiceField(choices=["charge", "tax", "rebate", "fee"])


class BillIn(serializers.Serializer):  # type: ignore[type-arg]
    document_id = serializers.UUIDField(required=False)
    bill_number = serializers.CharField(required=False)
    consumer_number = serializers.CharField(required=False, write_only=True)
    period_start = serializers.DateField(required=False)
    period_end = serializers.DateField(required=False)
    units_used = serializers.CharField(required=False)
    reading_previous = serializers.CharField(required=False)
    reading_current = serializers.CharField(required=False)
    previous_balance = MoneyIn(required=False)
    current_charges = MoneyIn(required=False)
    taxes = MoneyIn(required=False)
    rebates = MoneyIn(required=False)
    late_fees = MoneyIn(required=False)
    amount_due = MoneyIn()
    due_date = serializers.DateField(required=False)
    amount_after_due = MoneyIn(required=False)
    components = ComponentIn(many=True, required=False)
    extras = serializers.DictField(child=serializers.CharField(), required=False)


class MatchIn(serializers.Serializer):  # type: ignore[type-arg]
    entry_id = serializers.UUIDField()
    line_id = serializers.UUIDField()
    amount = MoneyIn()


class BillPaymentLineIn(serializers.Serializer):  # type: ignore[type-arg]
    occurrence_id = serializers.UUIDField()
    amount = MoneyIn()


class BillPaymentIn(serializers.Serializer):  # type: ignore[type-arg]
    from_account_id = serializers.UUIDField()
    date = serializers.DateField()
    method = serializers.ChoiceField(choices=list(METHODS))
    reference = serializers.CharField(required=False, allow_blank=True, max_length=100)
    total = MoneyIn(required=False)
    bills = BillPaymentLineIn(many=True, allow_empty=False, max_length=50)  # type: ignore[call-arg]


class AssignIn(serializers.Serializer):  # type: ignore[type-arg]
    occurrence_id = serializers.UUIDField(required=False)
    dismiss = serializers.BooleanField(default=False)


class CoverageIn(serializers.Serializer):  # type: ignore[type-arg]
    match_id = serializers.UUIDField()
    first_occurrence_id = serializers.UUIDField()
    periods_covered = serializers.IntegerField(min_value=2, max_value=60)
    offer_text = serializers.CharField(required=False)
    offer_paid_periods = serializers.IntegerField(required=False)
    offer_free_periods = serializers.IntegerField(required=False)


class MandateIn(serializers.Serializer):  # type: ignore[type-arg]
    type = serializers.ChoiceField(choices=["nach", "upi_autopay", "card_si"], required=False)
    payee_label = serializers.CharField(required=False)
    paying_account_id = serializers.UUIDField(required=False)
    max_amount = MoneyIn(required=False)
    frequency = serializers.ChoiceField(choices=SCHEDULES, required=False)
    reference = serializers.CharField(required=False, write_only=True)
    ended_on = serializers.DateField(required=False)


class SubscriptionCreateIn(serializers.Serializer):  # type: ignore[type-arg]
    proposal_id = serializers.UUIDField(required=False)
    provider = serializers.CharField(required=False)
    plan = serializers.CharField(required=False)
    price = MoneyIn(required=False)
    status = serializers.ChoiceField(choices=["trial", "active"], default="active")
    started_on = serializers.DateField(required=False)
    trial_ends_on = serializers.DateField(required=False)
    payment_method_label = serializers.CharField(required=False)
    category_id = serializers.UUIDField(required=False)
    terms = TermsIn()


class SubscriptionUpdateIn(serializers.Serializer):  # type: ignore[type-arg]
    plan = serializers.CharField(required=False)
    price = MoneyIn(required=False)
    status = serializers.ChoiceField(
        choices=["trial", "active", "paused", "cancelled"], required=False
    )
    cancelled_on = serializers.DateField(required=False)
    trial_ends_on = serializers.DateField(required=False)


class AnswerIn(serializers.Serializer):  # type: ignore[type-arg]
    answer = serializers.ChoiceField(choices=["cancelled", "moved", "acknowledged", "ignored"])
    new_price = MoneyIn(required=False)


class SettingsIn(serializers.Serializer):  # type: ignore[type-arg]
    auto_match_mode = serializers.ChoiceField(choices=["auto_fixed_single", "proposals_only"])


class RuleIn(serializers.Serializer):  # type: ignore[type-arg]
    scope = serializers.ChoiceField(choices=["household", "kind", "obligation"])
    scope_ref = serializers.CharField(required=False, allow_null=True)
    offsets_before = serializers.ListField(
        child=serializers.IntegerField(min_value=0, max_value=60)
    )
    overdue_offsets_after = serializers.ListField(
        child=serializers.IntegerField(min_value=1, max_value=30), required=False
    )
    annual_renewal_days = serializers.IntegerField(required=False, allow_null=True)
    trial_days = serializers.IntegerField(required=False, allow_null=True)


class PendingIn(serializers.Serializer):  # type: ignore[type-arg]
    kind = serializers.ChoiceField(
        choices=["create_obligation", "update_obligation", "create_coverage"]
    )
    payload = serializers.DictField()
