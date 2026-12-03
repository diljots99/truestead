"""RFC 9457 problem details with stable `code` values (constitution VIII)."""

from __future__ import annotations

from typing import Any

from django.http import Http404
from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import exception_handler

from pfm.common.tenancy import TenantNotSet

PROBLEM_CONTENT_TYPE = "application/problem+json"


class Problem(Exception):
    """A domain or application error that maps to a problem-details response."""

    status: int = status.HTTP_422_UNPROCESSABLE_ENTITY
    code = "invalid"
    title = "The request could not be processed"

    def __init__(self, detail: str, *, code: Any = None, **extra: Any) -> None:
        super().__init__(detail)
        self.detail = detail
        if code is not None:  # a one-off code for this instance (additive; subclasses set theirs)
            self.code = code
        self.extra = extra


class UnbalancedEntry(Problem):
    code = "unbalanced_entry"
    title = "The entry does not balance"


class FutureDated(Problem):
    code = "future_dated"
    title = "The entry is dated in the future"


class PeriodLocked(Problem):
    code = "period_locked"
    title = "The month is locked"


class AlreadyCorrected(Problem):
    status = status.HTTP_409_CONFLICT
    code = "already_corrected"
    title = "This entry has already been corrected"


class NotVisible(Problem):
    status = status.HTTP_404_NOT_FOUND
    code = "not_visible"
    title = "Not found"


class Conflict(Problem):
    status = status.HTTP_409_CONFLICT
    code = "conflict"
    title = "The request conflicts with the current state"


class IdempotencyKeyMissing(Problem):
    status = status.HTTP_400_BAD_REQUEST
    code = "idempotency_key_required"
    title = "An Idempotency-Key header is required"


class IdempotencyKeyReused(Problem):
    status = status.HTTP_409_CONFLICT
    code = "idempotency_key_reused"
    title = "This Idempotency-Key was used for a different request"


def problem_response(
    status_code: int, code: str, title: str, detail: str, **extra: Any
) -> Response:
    body = {
        "type": f"https://truestead.dev/problems/{code}",
        "title": title,
        "status": status_code,
        "detail": detail,
        "code": code,
        **extra,
    }
    return Response(body, status=status_code, content_type=PROBLEM_CONTENT_TYPE)


def problem_exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    if isinstance(exc, Problem):
        return problem_response(exc.status, exc.code, exc.title, exc.detail, **exc.extra)
    if isinstance(exc, (TenantNotSet, Http404)):
        return problem_response(404, "not_found", "Not found", "The resource was not found.")
    response = exception_handler(exc, context)
    if response is None:
        return None
    if isinstance(exc, exceptions.ValidationError):
        return problem_response(
            response.status_code,
            "validation_error",
            "Some fields need attention",
            "Check the highlighted fields.",
            errors=response.data,
        )
    detail = response.data.get("detail", "") if isinstance(response.data, dict) else ""
    code = getattr(getattr(exc, "default_code", None), "lower", lambda: "error")()
    return problem_response(response.status_code, code, str(detail) or "Error", str(detail))
