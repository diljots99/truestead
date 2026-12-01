"""Coverage API: /financial-accounts/{id}/coverage and /coverage (contracts/openapi.yaml)."""

from __future__ import annotations

import uuid

from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pfm.accounts.application import coverage
from pfm.common.api.household import IsHouseholdMember, request_actor


class AccountCoverageView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request, account_id: uuid.UUID) -> Response:
        return Response(
            coverage.for_account(
                request_actor(request),
                account_id,
                request.query_params.get("from"),
                request.query_params.get("to"),
            )
        )


class CoverageGapsView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        return Response(
            coverage.all_gaps(request_actor(request), request.query_params.get("cursor"))
        )
