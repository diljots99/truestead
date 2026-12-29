"""Health probes for load balancers and orchestrators.

`/healthz` says the process is serving. `/readyz` says it can also reach its database and cache.
Neither needs a sign-in or returns anything about the household.
"""

from __future__ import annotations

from collections.abc import Callable

from django.core.cache import cache
from django.db import connection
from django.http import HttpRequest, HttpResponse, JsonResponse


def ready() -> dict[str, bool]:
    checks: dict[str, bool] = {}
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        checks["database"] = True
    except Exception:  # any failure means "not ready"
        checks["database"] = False
    try:
        cache.set("readyz", "1", 10)
        checks["cache"] = cache.get("readyz") == "1"
    except Exception:
        checks["cache"] = False
    return checks


class ProbeMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        if request.path == "/healthz":
            return JsonResponse({"status": "ok"})
        if request.path == "/readyz":
            checks = ready()
            return JsonResponse(checks, status=200 if all(checks.values()) else 503)
        return self.get_response(request)
