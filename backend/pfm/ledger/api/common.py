"""Shared API helpers: the acting member, audit actor, money serialisation and pagination."""

from __future__ import annotations

from typing import Any

from rest_framework import serializers
from rest_framework.pagination import CursorPagination

from pfm.common.api.household import (
    IsHouseholdMember,
    OwnerOnly,
    audit_actor,
    request_actor,
    require_owner,
)
from pfm.common.money import Money

__all__ = [
    "CreatedCursorPagination",
    "IsHouseholdMember",
    "MoneyField",
    "OwnerOnly",
    "audit_actor",
    "money",
    "request_actor",
    "require_owner",
]


class MoneyField(serializers.Field):  # type: ignore[type-arg]
    """{"amount": "450.00", "currency": "INR"}: decimal strings only, floats rejected."""

    default_error_messages = {
        "invalid": 'Send money as {{"amount": "450.00", "currency": "INR"}} (amount as text).'
    }

    def to_representation(self, value: Money) -> dict[str, str]:
        return {"amount": value.as_string(), "currency": value.currency}

    def to_internal_value(self, data: Any) -> Money:
        if not isinstance(data, dict) or not isinstance(data.get("amount"), str):
            self.fail("invalid")
        try:
            return Money(data["amount"], data.get("currency", "INR"))
        except (ValueError, TypeError):
            self.fail("invalid")
            raise  # pragma: no cover (fail always raises)


def money(amount: Any, currency: str) -> dict[str, str]:
    return MoneyField().to_representation(Money(amount, currency))


class CreatedCursorPagination(CursorPagination):
    ordering = "-created_at"
    page_size = 50
    max_page_size = 200
    page_size_query_param = "page_size"
