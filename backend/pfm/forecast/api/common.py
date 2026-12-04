"""Shared pieces of the forecast API: money shapes, provenance, visibility, strict bodies."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from rest_framework.request import Request
from rest_framework.views import APIView

from pfm.common.api.household import IsHouseholdMember, request_actor
from pfm.common.problems import Problem
from pfm.forecast.application import ports as ports_mod
from pfm.forecast.application import runs
from pfm.forecast.domain import model as m
from pfm.forecast.infrastructure import models

CURRENCY = "INR"


class BadRequest(Problem):
    status = 400
    code = "invalid_request"
    title = "That request is not valid"


def money(value: Decimal | str | None) -> dict[str, str] | None:
    if value is None:
        return None
    return {"amount": format(m.q2(Decimal(value)), "f"), "currency": CURRENCY}


def rng(expected: Decimal, low: Decimal, high: Decimal) -> dict[str, Any]:
    return {"expected": money(expected), "low": money(low), "high": money(high)}


def amount_in(value: Any) -> Any:
    """A money field arrives as {amount, currency} or a bare decimal string."""
    if isinstance(value, dict):
        return value.get("amount")
    return value


def date_in(name: str, value: Any, *, required: bool = True) -> dt.date | None:
    if value in (None, ""):
        if required:
            raise BadRequest(f"{name} is required.")
        return None
    try:
        return dt.date.fromisoformat(str(value))
    except ValueError as exc:
        raise BadRequest(f"{name} must be a date like 2026-12-31.") from exc


def uuid_in(name: str, value: Any) -> uuid.UUID:
    try:
        return uuid.UUID(str(value))
    except ValueError as exc:
        raise BadRequest(f"{name} must be an id.") from exc


def check_fields(data: Any, allowed: set[str], required: set[str] = frozenset()) -> dict[str, Any]:  # type: ignore[assignment]
    """Refuse a body that is not an object, names unknown fields or lacks a required one."""
    if not isinstance(data, dict):
        raise BadRequest("Send a JSON object.")
    unknown = sorted(set(data) - allowed)
    if unknown:
        raise BadRequest("Not a field of this request: " + ", ".join(unknown) + ".")
    missing = sorted(required - set(data))
    if missing:
        raise BadRequest("Missing: " + ", ".join(missing) + ".")
    return dict(data)


class ForecastView(APIView):
    permission_classes = [IsHouseholdMember]


def visible_accounts(request: Request) -> set[str]:
    return ports_mod.get().accounts.visible_ids(request_actor(request))


def sees_everything(request: Request, result: m.Result) -> bool:
    visible = visible_accounts(request)
    return all(
        r.account_id in visible for r in result.balances if r.series == "account" and r.account_id
    )


def provenance(run: models.ForecastRun) -> dict[str, Any]:
    state = runs.status(run)
    return {
        "label": "projection",
        "run_id": str(run.id),
        "as_of": run.as_of_date.isoformat(),
        "computed_at": run.computed_at.isoformat(),
        "assumptions_url": "/api/v1/forecast/assumptions",
        "status": "current" if state["status"] == "fresh" else "stale",
        "stale_reason": state["reason"],
    }


def load(request: Request) -> tuple[models.ForecastRun, m.Result, dict[str, Any]]:
    run = runs.current()
    return run, runs.replay(run), provenance(run)


def basis_of(request: Request) -> str:
    value = request.query_params.get("basis", "responsibility")
    if value not in ("responsibility", "legal"):
        raise BadRequest("basis must be responsibility or legal.")
    return value


def page(rows: list[Any], request: Request) -> tuple[list[Any], str | None]:
    """Cursor paging by position: `cursor` is the offset, `limit` defaults to 50."""
    try:
        limit = max(1, min(int(request.query_params.get("limit", 50)), 200))
        start = max(0, int(request.query_params.get("cursor", 0)))
    except ValueError as exc:
        raise BadRequest("limit and cursor must be whole numbers.") from exc
    chunk = rows[start : start + limit]
    more = str(start + limit) if start + limit < len(rows) else None
    return chunk, more
