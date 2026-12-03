"""The DRF base view: private no-store responses, tenant context and consistent reads (T017)."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from pfm.common.api.household import IsHouseholdMember, request_actor
from pfm.common.problems import Problem
from pfm.identity.application import people
from pfm.networth.application.context import ViewContext, build_context


class DashboardThrottle(UserRateThrottle):
    """Dashboard reads are expensive: a per-user ceiling (T091)."""

    scope = "dashboard"
    rate = "120/min"


class DashboardView(APIView):
    permission_classes = [IsHouseholdMember]
    throttle_classes = [DashboardThrottle]

    def finalize_response(
        self, request: Request, response: Response, *a: Any, **kw: Any
    ) -> Response:
        response = super().finalize_response(request, response, *a, **kw)
        response["Cache-Control"] = "private, no-store"
        return response

    def context(self, request: Request, with_date: bool = True) -> ViewContext:
        q = request.query_params
        as_of: dt.date | None = None
        if with_date and q.get("as_of"):
            as_of = parse_date(q["as_of"], "as_of")
        household = frozenset(
            p.id for p in people.list_people(include_inactive=False) if p.in_household
        )
        return build_context(
            request_actor(request), q.get("scope"), q.get("basis"), as_of, household
        )


def parse_date(raw: str, name: str) -> dt.date:
    try:
        return dt.date.fromisoformat(raw)
    except ValueError as exc:
        raise Problem(f"{name} must be a date like 2026-11-30.") from exc


def parse_flag(raw: str | None) -> bool:
    return (raw or "").lower() in ("1", "true", "yes")


def parse_uuid(raw: str, name: str) -> uuid.UUID:
    try:
        return uuid.UUID(raw)
    except ValueError as exc:
        raise Problem(f"{name} must be an id.") from exc
