"""Dashboard endpoints: thin views over the application services (contract openapi.yaml)."""

from __future__ import annotations

import uuid
from typing import Any

from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from pfm.common.api.household import audit_actor, request_actor, require_owner
from pfm.common.idempotency import idempotent
from pfm.common.problems import Problem
from pfm.networth.api.base import DashboardView, parse_date, parse_flag, parse_uuid
from pfm.networth.application import (
    balance_sheet,
    cash_flow,
    dashboard,
    forecast,
    freshness,
    history,
    liquidity,
    settings,
    sharing,
    view_marks,
)
from pfm.networth.application.context import read_transaction


def _body(request: Request) -> dict[str, Any]:
    """The JSON body as an object (anything else is treated as empty and rejected by the caller)."""
    data = request.data
    return data if isinstance(data, dict) else {}


class DashboardRoot(DashboardView):
    def get(self, request: Request) -> Response:
        ctx = self.context(request)
        return Response(
            dashboard.dashboard(ctx, parse_flag(request.query_params.get("mark_viewed")))
        )


class BalanceSheetView(DashboardView):
    def get(self, request: Request) -> Response:
        with read_transaction():
            return Response(balance_sheet.balance_sheet(self.context(request)))


class LineItemsView(DashboardView):
    def get(self, request: Request, line_key: str) -> Response:
        ctx = self.context(request)
        with read_transaction():
            return Response(
                balance_sheet.line_items(ctx, line_key, request.query_params.get("cursor"))
            )


class UnknownsView(DashboardView):
    def get(self, request: Request) -> Response:
        with read_transaction():
            return Response(balance_sheet.unknowns(self.context(request)))


class FreshnessView(DashboardView):
    def get(self, request: Request) -> Response:
        with read_transaction():
            return Response(freshness.freshness(self.context(request)))


class LiquidityView(DashboardView):
    def get(self, request: Request) -> Response:
        with read_transaction():
            return Response(liquidity.liquidity(self.context(request)))


class CashFlowSeriesView(DashboardView):
    def get(self, request: Request) -> Response:
        ctx = self.context(request)
        q = request.query_params
        with read_transaction():
            return Response(cash_flow.series(ctx, q.get("from"), q.get("to")))


class CashFlowMonthView(DashboardView):
    def get(self, request: Request, month: str) -> Response:
        ctx = self.context(request)
        month = cash_flow.parse_month(month, "month")
        with read_transaction():
            return Response(cash_flow.month_json(ctx, month))


class HistoryView(DashboardView):
    def get(self, request: Request) -> Response:
        ctx = self.context(request, with_date=False)
        q = request.query_params
        first = parse_date(q["from"], "from") if q.get("from") else None
        last = parse_date(q["to"], "to") if q.get("to") else None
        with read_transaction():
            body = history.history(ctx, q.get("granularity", "month"), first, last)
        if parse_flag(q.get("mark_viewed")):
            view_marks.mark_viewed(ctx.user_id, ctx.key(f"history:{body['granularity']}"))
        return Response(body)


class ExplanationView(DashboardView):
    def get(self, request: Request) -> Response:
        ctx = self.context(request, with_date=False)
        q = request.query_params
        if not q.get("period_start") or not q.get("period_end"):
            raise Problem("Give period_start and period_end.")
        start, end = (
            parse_date(q["period_start"], "period_start"),
            parse_date(q["period_end"], "period_end"),
        )
        with read_transaction():
            return Response(history.explanation(ctx, start, end))


class ForecastTileView(DashboardView):
    def get(self, request: Request) -> Response:
        return Response(forecast.forecast_tile(self.context(request, with_date=False)))


class SharesView(DashboardView):
    def get(self, request: Request) -> Response:
        return Response(sharing.list_shares(request_actor(request)))

    @idempotent
    def post(self, request: Request) -> Response:
        grantee = parse_uuid(str(_body(request).get("grantee_person_id", "")), "grantee_person_id")
        body = sharing.grant(request_actor(request), grantee, audit_actor(request))
        return Response(body, status=status.HTTP_201_CREATED)


class ShareWithdrawView(DashboardView):
    @idempotent
    def post(self, request: Request, share_id: uuid.UUID) -> Response:
        return Response(sharing.withdraw(request_actor(request), share_id, audit_actor(request)))


class SharedWithMeView(DashboardView):
    def get(self, request: Request) -> Response:
        return Response(sharing.shared_with_me(request_actor(request)))


class SettingsView(DashboardView):
    def get(self, request: Request) -> Response:
        return Response({"stale_after_days": settings.stale_after_days()})

    def patch(self, request: Request) -> Response:
        require_owner(request)
        raw = _body(request).get("stale_after_days")
        if isinstance(raw, bool) or not isinstance(raw, int):
            raise Problem("Send stale_after_days as a whole number of days.")
        days = settings.update_stale_after_days(raw, audit_actor(request))
        return Response({"stale_after_days": days})
