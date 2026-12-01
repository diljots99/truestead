"""Period locking API (T093). Owner only; unlocking also needs recent re-authentication."""

from __future__ import annotations

from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pfm.common.idempotency import idempotent
from pfm.identity.application import membership
from pfm.identity.application.auth import RequiresRecentReauth
from pfm.ledger.api.common import IsHouseholdMember, audit_actor, request_actor
from pfm.ledger.application import periods


class LockingIn(serializers.Serializer):  # type: ignore[type-arg]
    enabled = serializers.BooleanField()


class UnlockIn(serializers.Serializer):  # type: ignore[type-arg]
    reason = serializers.CharField(max_length=1000)


class PeriodLockingView(APIView):
    permission_classes = [IsHouseholdMember]

    def put(self, request: Request) -> Response:
        body = LockingIn(data=request.data)
        body.is_valid(raise_exception=True)
        enabled = periods.set_locking(
            body.validated_data["enabled"], request_actor(request), audit_actor(request)
        )
        return Response({"enabled": enabled})

    def get(self, request: Request) -> Response:
        return Response({"enabled": membership.period_locking_enabled()})


class PeriodListView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        return Response(periods.list_periods(request_actor(request)))


class PeriodLockView(APIView):
    permission_classes = [IsHouseholdMember]

    @idempotent
    def post(self, request: Request, month: str) -> Response:
        period = periods.lock(month, request_actor(request), audit_actor(request))
        return Response({"month": period.month, "state": period.state})


class PeriodUnlockView(APIView):
    permission_classes = [IsHouseholdMember, RequiresRecentReauth]

    @idempotent
    def post(self, request: Request, month: str) -> Response:
        body = UnlockIn(data=request.data)
        body.is_valid(raise_exception=True)
        period = periods.unlock(
            month, body.validated_data["reason"], request_actor(request), audit_actor(request)
        )
        return Response({"month": period.month, "state": period.state})
