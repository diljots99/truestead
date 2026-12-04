"""The DRF base view for health: private no-store responses and the query from the request."""

from __future__ import annotations

import datetime as dt
from typing import Any

from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from pfm.common.api.household import IsHouseholdMember, request_actor
from pfm.common.problems import Problem
from pfm.health.application import ports as p
from pfm.health.application import scope
from pfm.networth.application.context import read_transaction


class HealthThrottle(UserRateThrottle):
    scope = "health"
    rate = "120/min"


class HealthView(APIView):
    permission_classes = [IsHouseholdMember]
    throttle_classes = [HealthThrottle]

    def finalize_response(
        self, request: Request, response: Response, *a: Any, **kw: Any
    ) -> Response:
        response = super().finalize_response(request, response, *a, **kw)
        response["Cache-Control"] = "private, no-store"
        return response

    def query(self, request: Request, with_date: bool = True) -> p.Query:
        q = request.query_params
        as_of = parse_date(q["as_of"], "as_of") if with_date and q.get("as_of") else None
        with read_transaction():
            return scope.query(
                request_actor(request), q.get("scope"), q.get("member_id"), q.get("basis"), as_of
            )


def parse_date(raw: str, name: str) -> dt.date:
    try:
        return dt.date.fromisoformat(raw)
    except ValueError as exc:
        raise Problem(f"{name} must be a date like 2026-11-30.") from exc
