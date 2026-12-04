"""GET /health-score, /summary and /components/{key} (T030)."""

from __future__ import annotations

from rest_framework.request import Request
from rest_framework.response import Response

from pfm.health.api.base import HealthView
from pfm.health.application import score
from pfm.networth.application.context import read_transaction


class ScoreView(HealthView):
    def get(self, request: Request) -> Response:
        q = self.query(request)
        with read_transaction():
            return Response(score.score(q))


class SummaryView(HealthView):
    def get(self, request: Request) -> Response:
        q = self.query(request)
        with read_transaction():
            return Response(score.summary_of(q))


class ComponentView(HealthView):
    def get(self, request: Request, component_key: str) -> Response:
        q = self.query(request)
        with read_transaction():
            return Response(score.component(q, component_key))
