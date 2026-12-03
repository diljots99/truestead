"""Insights API: recurring proposals, spending alerts, UPI views and thresholds."""

from __future__ import annotations

import datetime as dt
import uuid

from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pfm.common.clock import household_today
from pfm.common.problems import Problem
from pfm.insights.application import recurring, settings, spending_alerts, upi
from pfm.ledger.api.common import IsHouseholdMember, audit_actor, request_actor, require_owner


def _range(request: Request) -> tuple[dt.date, dt.date]:
    q = request.query_params
    today = household_today()
    try:
        start = dt.date.fromisoformat(q["from"]) if q.get("from") else today.replace(day=1)
        end = dt.date.fromisoformat(q["to"]) if q.get("to") else today
    except ValueError as exc:
        raise Problem("Use dates like 2026-11-01.") from exc
    return start, end


class RecurringListView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        require_owner(request)
        found = recurring.list_proposals(request.query_params.get("state", "proposed"))
        return Response({"results": [recurring.as_json(p) for p in found]})


class RecurringRunView(APIView):
    permission_classes = [IsHouseholdMember]

    def post(self, request: Request) -> Response:
        require_owner(request)
        return Response(
            {"created": len(recurring.run_detection())}, status=status.HTTP_202_ACCEPTED
        )


class RecurringAcceptView(APIView):
    permission_classes = [IsHouseholdMember]

    def post(self, request: Request, proposal_id: uuid.UUID) -> Response:
        require_owner(request)
        p = recurring.accept(
            request_actor(request), recurring.get(proposal_id), audit_actor(request)
        )
        return Response(recurring.as_json(p))


class RecurringDismissView(APIView):
    permission_classes = [IsHouseholdMember]

    def post(self, request: Request, proposal_id: uuid.UUID) -> Response:
        require_owner(request)
        recurring.dismiss(recurring.get(proposal_id), audit_actor(request))
        return Response(status=status.HTTP_204_NO_CONTENT)


class SpendingAlertListView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        require_owner(request)
        found = spending_alerts.list_alerts(request.query_params.get("state", "open"))
        return Response({"results": [spending_alerts.as_json(a) for a in found]})


class SpendingAlertDismissView(APIView):
    permission_classes = [IsHouseholdMember]

    def post(self, request: Request, alert_id: uuid.UUID) -> Response:
        require_owner(request)
        spending_alerts.dismiss(spending_alerts.get(alert_id), audit_actor(request))
        return Response(status=status.HTTP_204_NO_CONTENT)


class SpendingAlertExpectedView(APIView):
    permission_classes = [IsHouseholdMember]

    def post(self, request: Request, alert_id: uuid.UUID) -> Response:
        require_owner(request)
        spending_alerts.mark_expected(spending_alerts.get(alert_id), audit_actor(request))
        return Response(status=status.HTTP_204_NO_CONTENT)


class InsightSettingsView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        require_owner(request)
        return Response(settings.as_json())

    def put(self, request: Request) -> Response:
        require_owner(request)
        return Response(settings.update(dict(request.data), audit_actor(request)))


class UpiSummaryView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        start, end = _range(request)
        return Response(upi.summary(request_actor(request), start, end))


class UpiBreakdownView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        start, end = _range(request)
        by = request.query_params.get("by", "payee")
        if by not in ("payee", "vpa", "category", "account"):
            raise Problem("Group by payee, vpa, category or account.")
        return Response({"results": upi.breakdown(request_actor(request), start, end, by)})


class UpiTransactionsView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        start, end = _range(request)
        return Response({"results": upi.transactions(request_actor(request), start, end)})
