"""Matching settings API: /settings/accounts (contracts/openapi.yaml)."""

from __future__ import annotations

from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pfm.accounts.api.common import MoneyField, PercentField, StrictSerializer
from pfm.accounts.application import settings
from pfm.common.api.household import IsHouseholdMember, audit_actor, request_actor


class SettingsIn(StrictSerializer):
    transfer_window_days = serializers.IntegerField(min_value=0, max_value=10)
    fee_tolerance_amount = MoneyField()
    fee_tolerance_pct = PercentField()
    fx_tolerance_pct = PercentField()


class AccountSettingsView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        return Response(settings.settings_json(settings.get()))

    def put(self, request: Request) -> Response:
        body = SettingsIn(data=request.data)
        body.is_valid(raise_exception=True)
        d = body.validated_data
        row = settings.update(
            request_actor(request),
            audit_actor(request),
            transfer_window_days=d["transfer_window_days"],
            fee_tolerance_amount=d["fee_tolerance_amount"],
            fee_tolerance_pct=d["fee_tolerance_pct"],
            fx_tolerance_pct=d["fx_tolerance_pct"],
        )
        return Response(settings.settings_json(row))
