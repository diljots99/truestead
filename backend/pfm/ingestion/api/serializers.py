"""Request validation for the ingestion API (response shapes come from application/queries.py)."""

from __future__ import annotations

from rest_framework import serializers


class Money(serializers.Serializer):  # type: ignore[type-arg]
    amount = serializers.DecimalField(max_digits=19, decimal_places=4)
    currency = serializers.CharField(max_length=3)


class LineCorrection(serializers.Serializer):  # type: ignore[type-arg]
    reason = serializers.CharField(min_length=1, max_length=500)
    line_date = serializers.DateField(required=False)
    amount = Money(required=False)
    direction = serializers.ChoiceField(["debit", "credit"], required=False)
    running_balance = Money(required=False)
    description = serializers.CharField(max_length=500, required=False)


class StatementCorrection(serializers.Serializer):  # type: ignore[type-arg]
    reason = serializers.CharField(min_length=1, max_length=500)
    period_start = serializers.DateField(required=False)
    period_end = serializers.DateField(required=False)
    opening_balance = Money(required=False)
    closing_balance = Money(required=False)
    previous_balance = Money(required=False)
    total_amount_due = Money(required=False)


class AccountChoice(serializers.Serializer):  # type: ignore[type-arg]
    account_id = serializers.UUIDField(required=False)
    create = serializers.DictField(required=False)  # type: ignore[assignment]


class OpeningDecision(serializers.Serializer):  # type: ignore[type-arg]
    decision = serializers.ChoiceField(["set_opening_from_statement", "accept_gap"])
    reason = serializers.CharField(required=False, allow_blank=True)


class BulkDecisions(serializers.Serializer):  # type: ignore[type-arg]
    decisions = serializers.ListField(child=serializers.DictField(), min_length=1, max_length=500)


class UndoBody(serializers.Serializer):  # type: ignore[type-arg]
    reason = serializers.CharField(min_length=1, max_length=500)


class UnlockBody(serializers.Serializer):  # type: ignore[type-arg]
    password = serializers.CharField(max_length=200)
    remember = serializers.DictField(required=False)


class ImportSettings(serializers.Serializer):  # type: ignore[type-arg]
    auto_post = serializers.BooleanField()
    default_issuer_hint = serializers.CharField(allow_null=True, required=False, max_length=80)


class ColumnMapping(serializers.Serializer):  # type: ignore[type-arg]
    name = serializers.CharField(required=False, max_length=120)
    header_row = serializers.IntegerField(min_value=1, required=False, default=1)
    columns = serializers.DictField(child=serializers.CharField(max_length=200))
    date_format = serializers.CharField(max_length=30)
    amount_style = serializers.ChoiceField(
        ["separate_debit_credit", "signed_amount", "amount_with_drcr"]
    )
    declared_opening = Money(required=False)
    declared_closing = Money(required=False)


class _Sender(serializers.Serializer):  # type: ignore[type-arg]
    sender_address = serializers.CharField(max_length=254)
    institution_code = serializers.CharField(required=False, allow_null=True, max_length=32)
    accepts = serializers.ChoiceField(["statements", "alerts", "both"], default="statements")


class MailboxCreate(serializers.Serializer):  # type: ignore[type-arg]
    provider = serializers.ChoiceField(["gmail", "outlook", "imap"])
    address = serializers.EmailField()
    credential_kind = serializers.ChoiceField(["oauth_refresh", "app_password"])
    credential = serializers.CharField(write_only=True, max_length=4000)
    start_date = serializers.DateField()
    senders = _Sender(many=True)
    folders = serializers.ListField(child=serializers.CharField(max_length=100), required=False)
    imap_host = serializers.CharField(required=False, allow_null=True, max_length=253)
    imap_port = serializers.IntegerField(required=False, allow_null=True)
    store_other_attachments = serializers.BooleanField(default=False)


class MailboxUpdate(serializers.Serializer):  # type: ignore[type-arg]
    start_date = serializers.DateField(required=False)
    senders = _Sender(many=True, required=False)
    folders = serializers.ListField(child=serializers.CharField(max_length=100), required=False)
    credential = serializers.CharField(write_only=True, required=False, max_length=4000)


class DiscrepancyResolution(serializers.Serializer):  # type: ignore[type-arg]
    resolution = serializers.ChoiceField(["keep", "dismiss", "move"])
    account_id = serializers.UUIDField(required=False)


class AiReadingBody(serializers.Serializer):  # type: ignore[type-arg]
    enabled = serializers.BooleanField()
    provider = serializers.ChoiceField(["anthropic", "openai_compatible"])
    model = serializers.CharField(max_length=100)
    api_key = serializers.CharField(write_only=True, required=False, max_length=500)
    base_url = serializers.URLField(required=False, allow_null=True)
