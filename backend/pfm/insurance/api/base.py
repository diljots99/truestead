"""The DRF base view for insurance: private no-store responses, the actor and re-authentication."""

from __future__ import annotations

import datetime as dt
import json
from typing import Any

from django.core.serializers.json import DjangoJSONEncoder
from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from pfm.common.api import paging
from pfm.common.api.household import request_actor
from pfm.common.clock import get_clock
from pfm.common.tenancy import TenantNotSet
from pfm.identity.application.auth import ReauthenticationRequired, recently_authenticated
from pfm.identity.application.membership import Actor, Membership
from pfm.insurance.application import policies


class InsuranceThrottle(UserRateThrottle):
    scope = "insurance"
    rate = "240/min"


class IsMemberOrGuest(BasePermission):
    """Household members and guests (a guest sees only what a grant allows, by the resolver)."""

    def has_permission(self, request: Any, view: Any) -> bool:
        if not (request.user and request.user.is_authenticated):
            return False
        try:
            request_actor(request)
        except (Membership.DoesNotExist, TenantNotSet):
            return False
        return True


class InsuranceView(APIView):
    permission_classes = [IsMemberOrGuest]
    throttle_classes = [InsuranceThrottle]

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


def today() -> dt.date:
    return policies.today()


def now() -> dt.datetime:
    return get_clock().now()


def page(rows: list[Any], request: Request) -> dict[str, Any]:
    items: list[Any]
    items, nxt = paging.paginate(rows, request.query_params.get("cursor"))
    return {"items": items, "next_cursor": nxt}


def jsonable(data: Any) -> Any:
    """Dates, decimals and ids as plain JSON values, so a response can be stored for replay."""
    return json.loads(json.dumps(data, cls=DjangoJSONEncoder))


class JsonResponse(Response):
    def __init__(self, data: Any = None, **kwargs: Any) -> None:
        super().__init__(jsonable(data), **kwargs)
