"""Facts hash and month-end snapshot persistence (T055, research R8)."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
from collections.abc import Sequence
from decimal import Decimal

from pfm.common.clock import get_clock
from pfm.health.application import compute as comp
from pfm.health.application import ports as p
from pfm.health.application import settings as settings_app
from pfm.health.domain import scoring
from pfm.health.domain.types import Outcome, Total
from pfm.health.domain.unknown_reasons import message
from pfm.health.infrastructure import models as m
from pfm.health.infrastructure import repositories as repo

Q4 = Decimal("0.0001")


def _value(v: Decimal | None) -> str | None:
    return None if v is None else str(v.quantize(Q4))


def facts_hash(outcomes: Sequence[Outcome]) -> str:
    """SHA-256 over the ordered input rows, the unknown reasons and the window months."""
    rows = []
    for o in outcomes:
        rows.append(
            [
                o.key.value,
                o.unknown.value if o.unknown else None,
                [o.window[0].isoformat(), o.window[1].isoformat()] if o.window else None,
                [
                    [i.key, _value(i.value), i.unit, i.as_of.isoformat() if i.as_of else None]
                    for i in o.inputs
                ],
            ]
        )
    return hashlib.sha256(json.dumps(rows, separators=(",", ":")).encode()).hexdigest()


def _rows(total: Total) -> list[dict[str, object]]:
    out: list[dict[str, object]] = []
    for s in total.components:
        o = s.outcome
        out.append(
            {
                "component_key": s.key.value,
                "status": s.status,
                "unknown_reason": o.unknown.value if o.unknown else None,
                "unknown_message": message(o.unknown) if o.unknown else None,
                "metric": o.metric,
                "metric_unit": o.unit,
                "component_score": None if s.score is None else scoring.round_half_up(s.score, 4),
                "weight_pct": s.weight,
                "effective_weight_pct": None
                if s.effective_weight is None
                else scoring.round_half_up(s.effective_weight, 6),
                "contribution": None
                if s.contribution is None
                else scoring.round_half_up(s.contribution, 4),
                "is_stale": bool(o.stale),
                "stale_accounts": [
                    {
                        "account_id": a.account_id,
                        "name": a.name,
                        "last_reconciled": a.last_reconciled.isoformat()
                        if a.last_reconciled
                        else None,
                    }
                    for a in o.stale
                ],
                "window_start": o.window[0] if o.window else None,
                "window_end": o.window[1] if o.window else None,
                "notes": list(o.notes),
                "inputs": list(o.inputs),
            }
        )
    return out


def persist(c: comp.Computed, version: m.SettingsVersion) -> m.Snapshot:
    """Store a month-end score. Month-to-date scores are never stored (Q15)."""
    assert comp.is_month_end(c.q.as_of)
    total = c.total
    return repo.save_snapshot(
        person=c.q.person,
        basis=c.q.basis,
        as_of=c.q.as_of,
        version=version,
        status=total.status,
        known_weight=total.known_weight,
        score=None if total.score is None else scoring.round_half_up(total.score, 4),
        display=total.score_display,
        facts_hash=facts_hash([s.outcome for s in total.components]),
        computed_at=get_clock().now(),
        results=_rows(total),
    )


def ensure(q: p.Query, version: m.SettingsVersion) -> m.Snapshot:
    """The stored month-end snapshot for this version, computed and stored first if missing."""
    found = repo.find_snapshot(q.person, q.basis, q.as_of, version)
    if found is not None:
        return found
    return persist(comp.compute(q, repo.load_version(version)), version)


def for_month(q: p.Query, version: m.SettingsVersion | None = None) -> m.Snapshot:
    version = version or settings_app.in_force_at(_end_of_day(q.as_of))
    return ensure(q, version)


def _end_of_day(day: dt.date) -> dt.datetime:
    return dt.datetime.combine(day, dt.time(23, 59, 59), tzinfo=dt.UTC)
