"""Sets the request's household for the tenant context and the database session (research R7)."""

from __future__ import annotations

from collections.abc import Callable

from django.http import HttpRequest, HttpResponse

from pfm.common.tenancy import activate_tenant, deactivate_tenant

# Resolves the active membership's tenant for a user. Provided by the identity module at startup
# (pfm.identity.application.membership) to keep common free of identity imports.
TenantResolver = Callable[[HttpRequest], object]
_resolver: TenantResolver | None = None
# Resolves the household named inside a bearer access token (provided by the ingestion module).
BearerTenantResolver = Callable[[str], object]
_bearer_resolver: BearerTenantResolver | None = None


def set_tenant_resolver(resolver: TenantResolver) -> None:
    global _resolver
    _resolver = resolver


def set_bearer_tenant_resolver(resolver: BearerTenantResolver) -> None:
    global _bearer_resolver
    _bearer_resolver = resolver


class TenantMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        tenant_id = None
        user = getattr(request, "user", None)
        if _resolver is not None and user is not None and user.is_authenticated:
            tenant_id = _resolver(request)
        if tenant_id is None and _bearer_resolver is not None:
            header = request.headers.get("Authorization", "")
            if header.startswith("Bearer "):
                tenant_id = _bearer_resolver(header[7:].strip())
        if tenant_id is None:
            return self.get_response(request)
        token = activate_tenant(tenant_id)  # type: ignore[arg-type]
        try:
            return self.get_response(request)
        finally:
            deactivate_tenant(token)
