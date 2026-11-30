"""Shared API helpers: the acting member, audit actor, money serialisation and pagination."""

from __future__ import annotations

from typing import Any

from rest_framework import serializers
from rest_framework.pagination import CursorPagination
from rest_framework.permissions import BasePermission

from pfm.audit.application.services import AuditActor
from pfm.common.money import Money
from pfm.common.problems import Problem
from pfm.common.tenancy import TenantNotSet
from pfm.identity.application.membership import Actor, Membership, actor_for


class OwnerOnly(Problem):
    status = 403
    code = "owner_only"
    title = "Only the household owner can do this"


def request_actor(request: Any) -> Actor:
    cached = getattr(request, "_ts_actor", None)
    if cached is None:
        cached = actor_for(request.user.pk)
        request._ts_actor = cached
    return cached


def audit_actor(request: Any) -> AuditActor:
    return AuditActor(
        "user", str(request.user.pk), "api", request.headers.get("X-Request-Id", "")[:64]
    )


def require_owner(request: Any) -> None:
    if not request_actor(request).is_owner:
        raise OwnerOnly("Ask the household owner to do this.")


class IsHouseholdMember(BasePermission):
    def has_permission(self, request: Any, view: Any) -> bool:
        if not (request.user and request.user.is_authenticated):
            return False
        try:
            request_actor(request)
        except (Membership.DoesNotExist, TenantNotSet):
            return False  # signed in, but not a member of any household
        return True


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
