"""Authentication helpers: re-authentication for sensitive actions (research R10, FR-032)."""

from __future__ import annotations

from typing import Any

from rest_framework.permissions import BasePermission

from pfm.common.problems import Problem


class ReauthenticationRequired(Problem):
    status = 401
    code = "reauthentication_required"
    title = "Please confirm it's you"


def recently_authenticated(request: Any) -> bool:
    from allauth.account.internal.flows.reauthentication import did_recently_reauthenticate

    return bool(did_recently_reauthenticate(request))


class RequiresRecentReauth(BasePermission):
    """DRF permission: the user re-authenticated within ACCOUNT_REAUTHENTICATION_TIMEOUT."""

    def has_permission(self, request: Any, view: Any) -> bool:
        if not recently_authenticated(request._request):
            raise ReauthenticationRequired(
                "Re-authenticate (password, passkey or authenticator code) and try again."
            )
        return True
