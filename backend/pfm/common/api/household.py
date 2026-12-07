"""The acting member and household permission, shared by every module's API (not ledger-owned)."""

from __future__ import annotations

from typing import Any

from rest_framework.permissions import BasePermission

from pfm.audit.application.services import AuditActor
from pfm.common.problems import Problem
from pfm.common.tenancy import TenantNotSet
from pfm.identity.application.membership import Actor, Membership, actor_for


class OwnerOnly(Problem):
    status = 403
    code = "owner_only"
    title = "Only the household owner can do this"


def request_actor(request: Any) -> Actor:
    cached = getattr(request, "_ts_actor", None)
    if cached is None:
        cached = actor_for(request.user.pk)
        request._ts_actor = cached
    return cached


def audit_actor(request: Any) -> AuditActor:
    # A call made with an access token (the MCP connector) is recorded on the assistant channel,
    # with the token's id as the request id, so it can be told apart from a person using the app.
    channel, request_id = getattr(request, "_ts_audit_override", None) or (
        "api",
        request.headers.get("X-Request-Id", "")[:64],
    )
    return AuditActor("user", str(request.user.pk), channel, request_id)


def require_owner(request: Any) -> None:
    if not request_actor(request).is_owner:
        raise OwnerOnly("Ask the household owner to do this.")


class IsHouseholdMember(BasePermission):
    def has_permission(self, request: Any, view: Any) -> bool:
        if not (request.user and request.user.is_authenticated):
            return False
        try:
            actor = request_actor(request)
        except (Membership.DoesNotExist, TenantNotSet):
            return False  # signed in, but not a member of any household
        return actor.role != Membership.Role.GUEST  # guests reach only /api/v1/guest/*
