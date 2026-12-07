"""The DRF base view for credit: private no-store responses and the acting member."""

from __future__ import annotations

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
from pfm.common.tenancy import TenantNotSet
from pfm.identity.application.auth import ReauthenticationRequired, recently_authenticated
from pfm.identity.application.membership import Actor, Membership


class CreditThrottle(UserRateThrottle):
    scope = "credit"
    rate = "240/min"


class IsHouseholdMemberNoGuest(BasePermission):
    """Household owner and members; credit data has no guest access (FR-016)."""

    def has_permission(self, request: Any, view: Any) -> bool:
        if not (request.user and request.user.is_authenticated):
            return False
        try:
            return request_actor(request).role != Membership.Role.GUEST
        except (Membership.DoesNotExist, TenantNotSet):
            return False


class CreditView(APIView):
    permission_classes = [IsHouseholdMemberNoGuest]
    throttle_classes = [CreditThrottle]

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


def page(rows: list[Any], request: Request) -> dict[str, Any]:
    items: list[Any]
    items, nxt = paging.paginate(rows, request.query_params.get("cursor"))
    return {"items": items, "next_cursor": nxt}


def jsonable(data: Any) -> Any:
    return json.loads(json.dumps(data, cls=DjangoJSONEncoder))


class JsonResponse(Response):
    def __init__(self, data: Any = None, **kwargs: Any) -> None:
        super().__init__(jsonable(data), **kwargs)
