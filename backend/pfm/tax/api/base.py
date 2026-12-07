"""The DRF base view for tax: private no-store responses, parsing and re-authentication."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from pfm.common.api.household import IsHouseholdMember, request_actor
from pfm.identity.application.auth import ReauthenticationRequired, recently_authenticated
from pfm.identity.application.membership import Actor
from pfm.tax.application import errors


class TaxThrottle(UserRateThrottle):
    scope = "tax"
    rate = "120/min"


class TaxView(APIView):
    permission_classes = [IsHouseholdMember]
    throttle_classes = [TaxThrottle]

    def finalize_response(
        self, request: Request, response: Response, *a: Any, **kw: Any
    ) -> Response:
        response = super().finalize_response(request, response, *a, **kw)
        response["Cache-Control"] = "private, no-store"
        return response

    def actor(self, request: Request) -> Actor:
        return request_actor(request)


def require_reauth(request: Request) -> None:
    if not recently_authenticated(request._request):
        raise ReauthenticationRequired(
            "Re-authenticate (password, passkey or authenticator code) and try again."
        )


def year(request: Request, name: str = "financial_year", required: bool = True) -> int | None:
    raw = request.query_params.get(name)
    if raw is None or raw == "":
        if required:
            raise errors.Invalid("Give the financial year, for example financial_year=2026.")
        return None
    try:
        return int(raw)
    except ValueError as exc:
        raise errors.Invalid("The financial year must be a number like 2026.") from exc


def as_of(request: Request) -> dt.date | None:
    raw = request.query_params.get("as_of")
    if not raw:
        return None
    try:
        return dt.date.fromisoformat(raw)
    except ValueError as exc:
        raise errors.Invalid("as_of must be a date like 2026-11-30.") from exc


def body_date(value: Any, name: str) -> dt.date | None:
    if value in (None, ""):
        return None
    try:
        return dt.date.fromisoformat(str(value))
    except ValueError as exc:
        raise errors.Invalid(f"{name} must be a date like 2026-11-30.") from exc


def cursor_page(rows: list[Any], request: Request) -> tuple[list[Any], str | None]:
    from pfm.common.api import paging

    return paging.paginate(rows, request.query_params.get("cursor"))


def uid(value: Any) -> uuid.UUID:
    return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))
