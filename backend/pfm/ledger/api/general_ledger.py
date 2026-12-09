"""General ledger API: posted journal lines across accounts with running balance and totals."""

from __future__ import annotations

import datetime as dt
import uuid

from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pfm.ledger.api.common import IsHouseholdMember, request_actor
from pfm.ledger.application import general_ledger


def _date(raw: str | None, name: str) -> dt.date | None:
    if not raw:
        return None
    try:
        return dt.date.fromisoformat(raw)
    except ValueError as exc:
        raise serializers.ValidationError({name: "Use a date like 2026-11-30."}) from exc


class GeneralLedgerView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        params = request.query_params
        account = params.get("account_id")
        try:
            account_id = uuid.UUID(account) if account else None
        except ValueError as exc:
            raise serializers.ValidationError({"account_id": "Not a valid id."}) from exc
        start, end = _date(params.get("from"), "from"), _date(params.get("to"), "to")
        if start and end and start > end:
            raise serializers.ValidationError(
                {"from": "The start date must be on or before the end date."}
            )
        try:
            limit = int(params.get("page_size", general_ledger.DEFAULT_PAGE))
        except ValueError as exc:
            raise serializers.ValidationError({"page_size": "Use a whole number."}) from exc
        cursor = params.get("cursor")
        try:
            after = general_ledger.Position.decode(cursor) if cursor else None
        except general_ledger.BadCursor as exc:
            raise serializers.ValidationError({"cursor": "Not a valid cursor."}) from exc
        return Response(
            general_ledger.general_ledger(
                request_actor(request),
                account_id=account_id,
                date_from=start,
                date_to=end,
                search=(params.get("q") or "").strip() or None,
                after=after,
                limit=max(1, min(limit, general_ledger.MAX_PAGE)),
            )
        )
