"""Idempotency keys for creating POSTs (research R9, FR-036)."""

from __future__ import annotations

import datetime as dt
import functools
import hashlib
import json
from collections.abc import Callable
from typing import Any

from django.db import IntegrityError, models, transaction
from rest_framework.request import Request
from rest_framework.response import Response

from pfm.common.clock import get_clock
from pfm.common.problems import IdempotencyKeyMissing, IdempotencyKeyReused
from pfm.common.tenancy import TenantOwnedModel

KEY_TTL = dt.timedelta(hours=24)
HEADER = "Idempotency-Key"


class IdempotencyKey(TenantOwnedModel):
    key = models.CharField(max_length=200)
    request_fingerprint = models.CharField(max_length=64)
    response_status = models.PositiveSmallIntegerField()
    response_body = models.JSONField()
    created_at = models.DateTimeField()
    expires_at = models.DateTimeField()

    class Meta:
        app_label = "common"
        db_table = "idempotency_key"
        constraints = [
            models.UniqueConstraint(fields=["tenant_id", "key"], name="idempotency_key_unique")
        ]


def _plain(value: Any) -> Any:
    """Uploaded files count by their bytes, so two different files never share a fingerprint."""
    if hasattr(value, "read") and hasattr(value, "seek"):
        value.seek(0)
        digest = hashlib.sha256(value.read()).hexdigest()
        value.seek(0)
        return {"file_sha256": digest}
    return value


def fingerprint(request: Request) -> str:
    data = request.data
    if hasattr(data, "lists"):  # multipart form: a QueryDict
        data = {name: [_plain(v) for v in values] for name, values in data.lists()}
    body = json.dumps(data, sort_keys=True, default=str)
    raw = f"{request.method}\n{request.path}\n{body}".encode()
    return hashlib.sha256(raw).hexdigest()


def idempotent(view_method: Callable[..., Response]) -> Callable[..., Response]:
    """Decorate a DRF view method: same key + same body replays the stored response."""

    @functools.wraps(view_method)
    def wrapper(self: Any, request: Request, *args: Any, **kwargs: Any) -> Response:
        key = request.headers.get(HEADER, "").strip()
        if not key:
            raise IdempotencyKeyMissing("Send an Idempotency-Key header with this request.")
        fp = fingerprint(request)
        now = get_clock().now()
        stored = IdempotencyKey.objects.filter(key=key, expires_at__gt=now).first()
        if stored is not None:
            if stored.request_fingerprint != fp:
                raise IdempotencyKeyReused("This key was already used for a different request.")
            return Response(stored.response_body, status=stored.response_status)
        IdempotencyKey.objects.filter(key=key, expires_at__lte=now).delete()
        response = view_method(self, request, *args, **kwargs)
        if response.status_code < 500:
            try:
                with transaction.atomic():
                    IdempotencyKey.objects.create(
                        key=key,
                        request_fingerprint=fp,
                        response_status=response.status_code,
                        response_body=response.data,
                        created_at=now,
                        expires_at=now + KEY_TTL,
                    )
            except IntegrityError:  # a concurrent duplicate won the race: replay its result
                winner = IdempotencyKey.objects.get(key=key)
                return Response(winner.response_body, status=winner.response_status)
        return response

    return wrapper
