"""The DRF base for goals: private no-store responses, the caller, strict bodies."""

from __future__ import annotations

import datetime as dt
from typing import Any

from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from pfm.common.api.household import IsHouseholdMember, audit_actor, request_actor
from pfm.common.problems import Problem
from pfm.goals.application.context import Caller, caller_of, today
from pfm.goals.domain.types import GoalType  # noqa: F401  (kept for serializers' enum checks)


class GoalsThrottle(UserRateThrottle):
    scope = "goals"
    rate = "120/min"


class PreconditionRequired(Problem):
    status = 428
    code = "precondition_required"
    title = "Send the version you loaded"


class GoalsView(APIView):
    permission_classes = [IsHouseholdMember]
    throttle_classes = [GoalsThrottle]

    def finalize_response(
        self, request: Request, response: Response, *a: Any, **kw: Any
    ) -> Response:
        response = super().finalize_response(request, response, *a, **kw)
        response["Cache-Control"] = "private, no-store"
        return response

    def caller(self, request: Request) -> Caller:
        return caller_of(request_actor(request), audit_actor(request))

    def as_of(self, request: Request) -> dt.date:
        raw = request.query_params.get("as_of")
        if not raw:
            return today()
        return parse_date(raw, "as_of")

    def basis(self, request: Request) -> str:
        basis = request.query_params.get("basis") or "responsibility"
        if basis not in ("responsibility", "legal"):
            raise Problem("The basis is responsibility or legal.")
        return basis


def parse_date(raw: str, name: str) -> dt.date:
    try:
        return dt.date.fromisoformat(raw)
    except ValueError as exc:
        raise Problem(f"{name} must be a date like 2026-11-30.") from exc


def body(request: Request, allowed: set[str]) -> dict[str, Any]:
    """The JSON object body; an unknown field is refused (strict contract)."""
    data = request.data
    if not isinstance(data, dict):
        raise Problem("Send a JSON object.")
    unknown = set(data) - allowed
    if unknown:
        raise Problem(f"These fields aren't accepted: {', '.join(sorted(unknown))}.")
    return dict(data)


def money_in(raw: Any) -> Any:
    """A Money object {amount, currency} or a plain decimal string; INR only."""
    if isinstance(raw, dict):
        if raw.get("currency", "INR") != "INR":
            raise Problem("Goals are in rupees (INR) only.")
        return raw.get("amount")
    return raw
