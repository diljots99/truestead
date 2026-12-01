"""Shared API pieces for the accounts module."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal, InvalidOperation
from typing import Any

from rest_framework import serializers

from pfm.common.money import Money, MoneyError
from pfm.common.problems import Problem


class StrictSerializer(serializers.Serializer):  # type: ignore[type-arg]
    """Refuses fields it does not know. No password, PIN, CVV or OTP field exists, and one sent
    by mistake is rejected rather than ignored (FR-036)."""

    def to_internal_value(self, data: Any) -> Any:
        unknown = sorted(set(data) - set(self.fields)) if isinstance(data, dict) else []
        if unknown:
            raise serializers.ValidationError(
                {name: "This field isn't accepted here." for name in unknown}
            )
        return super().to_internal_value(data)


class MoneyField(serializers.Field):  # type: ignore[type-arg]
    """{"amount": "450.00", "currency": "INR"} with the amount as text, never a JSON number."""

    default_error_messages = {"invalid": 'Use {{"amount": "450.00", "currency": "INR"}}.'}

    def to_internal_value(self, data: Any) -> Money:
        if not isinstance(data, dict) or set(data) - {"amount", "currency"}:
            self.fail("invalid")
        amount = data.get("amount")
        if not isinstance(amount, str):
            self.fail("invalid")
        try:
            return Money(amount, data.get("currency", "INR"))
        except (MoneyError, TypeError, InvalidOperation) as exc:
            raise serializers.ValidationError(f"{amount!r} is not an amount.") from exc


class PercentField(serializers.Field):  # type: ignore[type-arg]
    """A percentage as text, like "33.333334". Never a JSON number (it would pass through float)."""

    default_error_messages = {"invalid": 'Send the percentage as text, for example "50".'}

    def to_internal_value(self, data: Any) -> Decimal:
        if not isinstance(data, str):
            self.fail("invalid")
        try:
            return Decimal(data)
        except InvalidOperation:
            self.fail("invalid")


class ShareIn(StrictSerializer):
    person_id = serializers.UUIDField()
    legal_pct = PercentField()
    responsibility_pct = PercentField(required=False, allow_null=True)


def raw_shares(items: list[dict[str, Any]]) -> list[tuple[uuid.UUID, Decimal, Decimal | None]]:
    return [(i["person_id"], i["legal_pct"], i.get("responsibility_pct")) for i in items]


def query_date(raw: str | None, name: str) -> dt.date | None:
    if not raw:
        return None
    try:
        return dt.date.fromisoformat(raw)
    except ValueError as exc:
        raise Problem(f"{name} must be a date like 2026-11-30.") from exc


def query_basis(raw: str | None) -> str:
    if raw in (None, ""):
        return "responsibility"
    if raw not in ("responsibility", "legal"):
        raise Problem("basis must be responsibility or legal.")
    return raw
