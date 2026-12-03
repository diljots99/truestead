"""Stamping: data state, to-date flag and the content hash (research R7, decision Q1)."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
from collections.abc import Iterable
from decimal import Decimal
from typing import Any

from pfm.reporting.domain.model import Stamp
from pfm.reporting.domain.periods import Period, month_keys


def data_state(locking_on: bool, months_touched: Iterable[str], locked: set[str]) -> str:
    """`final` only when locking is on and every month the report touches is locked."""
    months = list(months_touched)
    if locking_on and months and all(m in locked for m in months):
        return "final"
    return "provisional"


def months_for(periods: Iterable[Period]) -> list[str]:
    seen: dict[str, None] = {}
    for period in periods:
        for key in month_keys(period):
            seen[key] = None
    return list(seen)


def _canonical(value: Any) -> Any:
    if isinstance(value, Decimal):
        return format(value.normalize(), "f") if value != 0 else "0"
    if isinstance(value, dict):
        return {str(k): _canonical(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_canonical(v) for v in value]
    return value


def canonical_json(value: Any) -> str:
    return json.dumps(_canonical(value), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def result_hash(result: Any, checks: Any) -> str:
    """SHA-256 of the canonical JSON of the result and its checks."""
    payload = canonical_json({"result": result, "checks": checks})
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def build_stamp(
    *,
    now: dt.datetime,
    today: dt.date,
    periods: Iterable[Period],
    locking_on: bool,
    locked: set[str],
    incomplete: bool,
    valuation_dates: dict[str, Any],
    result: Any,
    checks: Any,
) -> Stamp:
    plist = list(periods)
    return Stamp(
        generated_at=now,
        data_state=data_state(locking_on, months_for(plist), locked),
        to_date=any(p.is_to_date(today) for p in plist),
        incomplete=incomplete,
        valuation_dates=valuation_dates,
        result_hash=result_hash(result, checks),
    )
