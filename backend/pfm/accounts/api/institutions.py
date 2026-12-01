"""Institutions API: GET /institutions (contracts/openapi.yaml)."""

from __future__ import annotations

from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pfm.accounts.application import institutions
from pfm.common.api.household import IsHouseholdMember

KINDS = [
    "bank",
    "small_finance_bank",
    "payments_bank",
    "card_issuer",
    "nbfc",
    "post_office",
    "wallet_provider",
    "custom",
]


class InstitutionQuery(serializers.Serializer):  # type: ignore[type-arg]
    q = serializers.CharField(required=False, allow_blank=True, max_length=100)
    kind = serializers.ChoiceField(choices=KINDS, required=False)


class InstitutionListView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        query = InstitutionQuery(data=request.query_params.dict())
        query.is_valid(raise_exception=True)
        rows = institutions.search(query.validated_data.get("q"), query.validated_data.get("kind"))
        return Response(
            [
                {
                    "code": r.code,
                    "custom_institution_id": r.custom_institution_id,
                    "name": r.name,
                    "short_name": r.short_name,
                    "kind": r.kind,
                }
                for r in rows
            ]
        )
