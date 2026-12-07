"""Plumbing shared by the asset views: money, dates and ids in and out; unknown fields refused."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal, InvalidOperation
from typing import Any

from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

from pfm.audit.application.services import AuditActor
from pfm.common.api.household import IsHouseholdMember, audit_actor
from pfm.common.problems import Problem


class AssetView(APIView):
    permission_classes: list[type[BasePermission]] = [IsHouseholdMember]


def dec(value: Any, field: str = "amount", required: bool = False) -> Decimal | None:
    if isinstance(value, dict):
        value = value.get("amount")
    if value in (None, ""):
        if required:
            raise Problem(f"Enter {field.replace('_', ' ')}.")
        return None
    try:
        return Decimal(str(value))
    except InvalidOperation as exc:
        raise Problem(f"{field.replace('_', ' ').capitalize()} isn't a number.") from exc


def day(value: Any, field: str = "date", required: bool = False) -> dt.date | None:
    if value in (None, ""):
        if required:
            raise Problem(f"Enter {field.replace('_', ' ')}.")
        return None
    try:
        return dt.date.fromisoformat(str(value))
    except ValueError as exc:
        raise Problem(f"{field.replace('_', ' ').capitalize()} must look like 2026-12-31.") from exc


def uid(value: Any) -> uuid.UUID | None:
    if value in (None, ""):
        return None
    try:
        return uuid.UUID(str(value))
    except ValueError as exc:
        raise Problem("That isn't a valid id.") from exc


def body(request: Request, allowed: set[str] | None = None) -> dict[str, Any]:
    """The JSON object; with `allowed`, any other key is refused (no credential fields)."""
    data = request.data
    if not isinstance(data, dict):
        raise Problem("Send a JSON object.")
    if allowed is not None:  # pragma: no branch
        extra = sorted(set(data) - allowed)
        if extra:
            raise Problem(
                f"These fields aren't accepted: {', '.join(extra)}.", code="unknown_field"
            )
    return dict(data)


def principal_audit(request: Request) -> AuditActor:
    """Who is acting. A request flagged as the assistant gets the assistant's (lesser) principal."""
    base = audit_actor(request)
    if request.headers.get("X-Principal-Type") == "assistant":
        return AuditActor("assistant", base.actor_id, base.channel, base.request_id)
    return base


def need_day(value: Any, field: str = "date") -> dt.date:
    found = day(value, field, True)
    assert found is not None
    return found


def need_uid(value: Any, field: str = "id") -> uuid.UUID:
    found = uid(value)
    if found is None:
        raise Problem(f"Enter {field.replace('_', ' ')}.")
    return found


def need_dec(value: Any, field: str = "amount") -> Decimal:
    found = dec(value, field, True)
    assert found is not None
    return found
