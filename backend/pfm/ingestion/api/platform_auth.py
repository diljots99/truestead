"""Access tokens for the owner's own tools (the MCP connector): the whole API, as the owner.

A token is an assistant grant that holds `platform:read` (read-only) or `platform:write` (which
also allows changes). It acts as the owner who made it, so every household rule applies exactly as
in the app: roles, row-level security, write-once entries and the audit trail. Each call is checked
against the token's scopes, rate limited and audited. The owner can revoke the token at once in
Settings, and a token stops working if its owner is no longer the household owner.

This module is named in the REST framework settings, so it imports the platform lazily (inside
the methods) to avoid a circular import while settings are loading.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from rest_framework.authentication import BaseAuthentication
from rest_framework.permissions import SAFE_METHODS
from rest_framework.request import Request

if TYPE_CHECKING:
    from pfm.ingestion.infrastructure.models import AssistantGrant


class PlatformTokenAuthentication(BaseAuthentication):
    """`Authorization: Bearer tsa_...` for a token with a platform scope. Anything else falls
    through to the next authentication class (the session), or to a view's own grant handling."""

    def authenticate(self, request: Request) -> tuple[Any, AssistantGrant] | None:
        from pfm.ingestion.application import assistant

        header = request.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            return None
        token = header[7:].strip()
        if assistant.tenant_of(token) is None:
            return None
        grant = assistant.authenticate(token)  # the household is already active (middleware)
        if not {assistant.PLATFORM_READ, assistant.PLATFORM_WRITE} & set(grant.scopes):
            return None  # an assistant grant for readers or rules: those views check it themselves
        write = request.method not in SAFE_METHODS
        needed = assistant.PLATFORM_WRITE if write else assistant.PLATFORM_READ
        assistant.require(grant, needed, f"{request.method} {request.path}")
        user = self._owner(grant)
        request._ts_audit_override = ("assistant", f"grant:{grant.id}")  # type: ignore[attr-defined]
        return (user, grant)

    def authenticate_header(self, request: Request) -> str:
        return "Bearer"

    @staticmethod
    def _owner(grant: AssistantGrant) -> Any:
        from django.contrib.auth import get_user_model

        from pfm.identity.application.membership import Membership
        from pfm.ingestion.application.assistant import Revoked

        try:
            user_id = int(grant.granted_by)
        except ValueError:
            raise Revoked("Ask the owner to make a new access token.") from None
        is_owner = Membership.objects.filter(
            user_id=user_id, role=Membership.Role.OWNER, active=True
        ).exists()
        user = get_user_model().objects.filter(pk=user_id, is_active=True).first()
        if user is None or not is_owner:
            raise Revoked("This token's owner is no longer the household owner.")
        return user
