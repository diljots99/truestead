"""Reports API (T047): trial balance and category totals.

These aggregate the whole household's books, so in F01 they are owner-only: a member's view would
otherwise reveal accounts they can't see (FR-040a). Member dashboards come with F07.
"""

from __future__ import annotations

import datetime as dt

from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pfm.ledger.api.common import IsHouseholdMember, require_owner
from pfm.ledger.application import queries


def required_date(request: Request, name: str) -> dt.date:
    raw = request.query_params.get(name)
    if not raw:
        raise serializers.ValidationError({name: "This query parameter is required."})
    try:
        return dt.date.fromisoformat(raw)
    except ValueError as exc:
        raise serializers.ValidationError({name: "Use a date like 2026-11-30."}) from exc


class TrialBalanceView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        require_owner(request)
        return Response(queries.trial_balance(required_date(request, "as_of")))


class CategoryTotalsView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        require_owner(request)
        start, end = required_date(request, "from"), required_date(request, "to")
        if start > end:
            raise serializers.ValidationError(
                {"from": "The start date must be on or before the end date."}
            )
        return Response(queries.category_totals(start, end))
