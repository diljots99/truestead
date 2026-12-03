"""Plumbing shared by the loan views: money in and out, parsing, loan lookup."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal, InvalidOperation
from typing import Any

from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

from pfm.common.api.household import IsHouseholdMember, request_actor
from pfm.common.problems import Problem
from pfm.loans.application import core


class LoanView(APIView):
    permission_classes: list[type[BasePermission]] = [IsHouseholdMember]

    def loan(self, request: Request, loan_id: uuid.UUID) -> Any:
        return core.get_loan(request_actor(request), loan_id)


def money_out(amount: Decimal | None, currency: str = "INR") -> dict[str, str] | None:
    return None if amount is None else {"amount": f"{Decimal(amount):.2f}", "currency": currency}


def dec(value: Any, field: str = "amount", required: bool = False) -> Decimal | None:
    """A decimal from a string, a number or a Money object; None when absent."""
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


def body(request: Request) -> dict[str, Any]:
    """The JSON body as a dict (a list or other shape is a plain-words refusal)."""
    data = request.data
    if not isinstance(data, dict):
        raise Problem("Send a JSON object.")
    return data
