"""History, one recomputed month, and the change explanation (T059)."""

from __future__ import annotations

from rest_framework.request import Request
from rest_framework.response import Response

from pfm.health.api.base import HealthView, parse_date
from pfm.health.application import history


class HistoryView(HealthView):
    def get(self, request: Request) -> Response:
        q = self.query(request, with_date=False)
        params = request.query_params
        first = parse_date(params["from"], "from") if params.get("from") else None
        last = parse_date(params["to"], "to") if params.get("to") else None
        return Response(
            history.history(q, first, last, params.get("settings_view"), params.get("cursor"))
        )


class MonthView(HealthView):
    def get(self, request: Request, month: str) -> Response:
        q = self.query(request, with_date=False)
        return Response(history.recompute(q, parse_date(month, "month")))


class ExplanationView(HealthView):
    def get(self, request: Request, month: str) -> Response:
        q = self.query(request, with_date=False)
        view = request.query_params.get("settings_view")
        return Response(history.explanation(q, parse_date(month, "month"), view))
