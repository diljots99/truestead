"""The current score, one component, and the compact summary (T028, T030, T076)."""

from __future__ import annotations

import datetime as dt
from typing import Any

from pfm.health.application import compute as comp
from pfm.health.application import errors, present, snapshots
from pfm.health.application import ports as p
from pfm.health.application import settings as settings_app
from pfm.health.domain import scoring, summary
from pfm.health.domain.defaults import GUIDANCE_LABEL
from pfm.health.domain.types import Key


def compute(q: p.Query) -> comp.Computed:
    """Computed on read with the settings in force now; stored only as a month-end snapshot."""
    c = comp.compute(q, settings_app.current())
    if comp.is_month_end(q.as_of) and q.as_of <= q.today:
        snapshots.ensure(q, settings_app.current_row())
    return c


def score(q: p.Query) -> dict[str, Any]:
    return present.computed_json(compute(q))


def component(q: p.Query, key: str) -> dict[str, Any]:
    try:
        k = Key(key)
    except ValueError as exc:
        raise errors.NotFound("There is no such component.") from exc
    c = compute(q)
    scored = next(s for s in c.total.components if s.key is k)
    shown = scoring.display_contributions(c.total)
    return {
        "result": present.component_json(scored, shown.get(k), c.gaps.get(k)),
        "bands": [
            {"threshold": present.dec(b.threshold), "score": present.dec(b.score)}
            for b in c.settings.bands[k]
        ],
        "inputs": [present.input_json(i) for i in scored.outcome.inputs],
        "settings": present.settings_ref(c.settings),
    }


def previous_month_end(day: dt.date) -> dt.date:
    return day.replace(day=1) - dt.timedelta(days=1)


def summary_of(q: p.Query) -> dict[str, Any]:
    """The tile for the dashboard (010 renders it) and the assistant: read-only."""
    c = compute(q)
    last = previous_month_end(q.as_of if not comp.is_month_end(q.as_of) else q.as_of.replace(day=1))
    prior = snapshots.for_month(_at(q, last))
    change = (
        c.total.score_display - prior.score_display
        if c.total.score_display is not None and prior.score_display is not None
        else None
    )
    weakest = summary.weakest(c.total)
    return {
        "as_of": q.as_of.isoformat(),
        "status": c.total.status,
        "score_display": c.total.score_display,
        "known_weight_pct": present.dec(c.total.known_weight),
        "change_since_last_month": change,
        "weakest_component": weakest.value if weakest else None,
        "guidance_label": GUIDANCE_LABEL,
    }


def _at(q: p.Query, day: dt.date) -> p.Query:
    return p.Query(q.person, q.basis, day, q.today, q.is_owner, q.actor_person, q.user_id)
