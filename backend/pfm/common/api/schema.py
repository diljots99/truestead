"""The OpenAPI schema view, generated once per process.

drf-spectacular walks every route and serializer on every request (seconds on a dev machine). The
schema only changes when the code does, and a code change restarts the process, so the generated
document is kept in memory per (version, language) and reused.
"""

from __future__ import annotations

from typing import Any

from drf_spectacular.views import SpectacularAPIView
from rest_framework.request import Request
from rest_framework.response import Response

_generated: dict[tuple[str | None, str], Any] = {}


def clear_schema_cache() -> None:
    _generated.clear()


class CachedSpectacularAPIView(SpectacularAPIView):
    def _get_schema_response(self, request: Request) -> Response:
        version = self.api_version or request.version or self._get_version_parameter(request)  # type: ignore[no-untyped-call]
        key = (version, request.GET.get("lang", ""))
        if key not in _generated:
            _generated[key] = super()._get_schema_response(request).data  # type: ignore[no-untyped-call]
        filename = self._get_filename(request, version)  # type: ignore[no-untyped-call]
        return Response(
            data=_generated[key], headers={"Content-Disposition": f'inline; filename="{filename}"'}
        )
