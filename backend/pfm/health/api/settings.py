"""Settings endpoints: members read, the owner writes (T048)."""

from __future__ import annotations

from typing import Any

from rest_framework.request import Request
from rest_framework.response import Response

from pfm.common.api.household import audit_actor, require_owner
from pfm.common.idempotency import idempotent
from pfm.health.api.base import HealthView
from pfm.health.application import settings


class SettingsView(HealthView):
    def get(self, request: Request) -> Response:
        return Response(settings.as_json(settings.current()))

    @idempotent
    def put(self, request: Request) -> Response:
        require_owner(request)
        body: dict[str, Any] = request.data if isinstance(request.data, dict) else {}
        saved = settings.save(body, request.headers.get("If-Match"), audit_actor(request))
        return Response(settings.as_json(saved))


class ResetView(HealthView):
    @idempotent
    def post(self, request: Request) -> Response:
        require_owner(request)
        return Response(settings.as_json(settings.reset(audit_actor(request))))


class VersionsView(HealthView):
    def get(self, request: Request) -> Response:
        return Response(settings.versions(request.query_params.get("cursor")))
