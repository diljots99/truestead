"""Month-end history, one recomputed month, and the change explanation (T056, T057)."""

from __future__ import annotations

import datetime as dt
from calendar import monthrange
from decimal import Decimal
from typing import Any

from pfm.health.application import compute as comp
from pfm.health.application import errors, present, snapshots
from pfm.health.application import ports as p
from pfm.health.application import settings as settings_app
from pfm.health.application.score import _at, previous_month_end
from pfm.health.domain import attribution, scoring
from pfm.health.domain.gap_templates import plain, rupees
from pfm.health.domain.types import ALL_KEYS, Total
from pfm.health.infrastructure import models as m
from pfm.health.infrastructure import repositories as repo

PAGE = 24
VIEWS = ("at_time", "current")


def _view(raw: str | None) -> str:
    view = raw or "at_time"
    if view not in VIEWS:
        raise errors.Problem("The settings view is at_time or current.")
    return view


def _month_end(day: dt.date) -> dt.date:
    return day.replace(day=monthrange(day.year, day.month)[1])


def _months_back(day: dt.date, count: int) -> dt.date:
    index = day.year * 12 + day.month - 1 - count
    return dt.date(index // 12, index % 12 + 1, 1)


def month_ends(first: dt.date, last: dt.date) -> list[dt.date]:
    out: list[dt.date] = []
    day = _month_end(first)
    while day <= last:
        out.append(day)
        day = _month_end(day + dt.timedelta(days=1))
    return out


def _total_for(q: p.Query, view: str) -> tuple[Total, m.Snapshot]:
    """One month's result in the chosen view. `current` rescoring uses the stored inputs only."""
    snap = snapshots.for_month(q)
    if view == "at_time":
        settings = repo.load_version(snap.settings_version)
    else:
        settings = settings_app.current()
    return scoring.score(repo.outcomes_of(snap), settings), snap


def history(
    q: p.Query, first: dt.date | None, last: dt.date | None, view: str | None, cursor: str | None
) -> dict[str, Any]:
    shown = _view(view)
    latest = q.today if comp.is_month_end(q.today) else previous_month_end(q.today)
    end = min(_month_end(last), latest) if last else latest
    start = first or _months_back(end, 11)
    days = month_ends(start, end)
    if cursor:
        try:
            after = dt.date.fromisoformat(cursor)
        except ValueError as exc:
            raise errors.Problem("That page marker isn't valid.") from exc
        days = [d for d in days if d >= after]
    page, rest = days[:PAGE], days[PAGE:]
    items = []
    for day in page:
        total, snap = _total_for(_at(q, day), shown)
        shown_parts = scoring.display_contributions(total)
        items.append(
            {
                "month_end": day.isoformat(),
                "status": total.status,
                "score_display": total.score_display,
                "known_weight_pct": present.dec(total.known_weight),
                "settings_version_no": snap.settings_version.version_no
                if shown == "at_time"
                else settings_app.current().version_no,
                "facts_changed": False,
                "components": [
                    {
                        "key": s.key.value,
                        "status": s.status,
                        "score": present.dec(s.score, 1),
                        "contribution": present.dec(shown_parts.get(s.key)),
                    }
                    for s in total.components
                ],
            }
        )
    return {
        "settings_view": shown,
        "items": items,
        "next_cursor": rest[0].isoformat() if rest else None,
    }


def _check_month(q: p.Query, month: dt.date) -> None:
    if not comp.is_month_end(month) or month > q.today:
        raise errors.NotFound("There is no month-end score for that date.")


def recompute(q: p.Query, month: dt.date) -> dict[str, Any]:
    """A past month recomputed from the providers now. The stored snapshot is never replaced."""
    _check_month(q, month)
    at = _at(q, month)
    version = settings_app.in_force_at(snapshots._end_of_day(month))
    stored = repo.find_snapshot(at.person, at.basis, month, version)
    fresh = comp.compute(at, repo.load_version(version))
    if stored is None:
        snapshots.persist(fresh, version)
        stored_hash = snapshots.facts_hash([s.outcome for s in fresh.total.components])
    else:
        stored_hash = stored.facts_hash
    fresh_hash = snapshots.facts_hash([s.outcome for s in fresh.total.components])
    changed = fresh_hash != stored_hash
    inputs: list[dict[str, Any]] = []
    if changed and stored is not None:
        inputs = _changed_inputs(repo.outcomes_of(stored), fresh)
    return {
        "score": present.computed_json(fresh, facts_changed=changed),
        "matches_stored": not changed,
        "facts_changed": changed,
        "changed_inputs": inputs,
    }


def _changed_inputs(stored: list[Any], fresh: comp.Computed) -> list[dict[str, Any]]:
    out = []
    for before, s in zip(stored, fresh.total.components, strict=True):
        was = {i.key: i for i in before.inputs}
        for i in s.outcome.inputs:
            old = was.get(i.key)
            a = None if old is None or old.value is None else old.value.quantize(snapshots.Q4)
            b = None if i.value is None else i.value.quantize(snapshots.Q4)
            if a != b:
                out.append(
                    {
                        "component_key": s.key.value,
                        "input_key": i.key,
                        "label": i.label,
                        "before": present.dec(a),
                        "after": present.dec(b),
                    }
                )
    return out


def _reason(label: str, unit: str, before: Decimal | None, after: Decimal | None) -> str:
    if before is None or after is None:
        return f"{label} is now {'known' if after is not None else 'unknown'}"
    verb = "rose" if after > before else "fell"
    amount = abs(after - before)
    shown = rupees(amount) if unit == "inr" else plain(amount)
    return f"{label} {verb} by {shown}"


def explanation(q: p.Query, month: dt.date, view: str | None) -> dict[str, Any]:
    shown = _view(view)
    _check_month(q, month)
    prev = previous_month_end(month.replace(day=1))
    now_total, now_snap = _total_for(_at(q, month), shown)
    was_total, was_snap = _total_for(_at(q, prev), shown)
    base: dict[str, Any] = {
        "month_end": month.isoformat(),
        "previous_month_end": prev.isoformat(),
        "settings_view": shown,
        "settings_changed": shown == "at_time"
        and now_snap.settings_version_id != was_snap.settings_version_id,
    }
    if now_total.score is None or was_total.score is None:
        return {**base, "change": None, "parts": [], "note": "One of the two months has no score."}
    change = now_total.score_display - was_total.score_display  # type: ignore[operator]
    after = {s.key: s.contribution or Decimal(0) for s in now_total.components}
    before = {s.key: s.contribution or Decimal(0) for s in was_total.components}
    deltas = {k.value: after[k] - before[k] for k in ALL_KEYS}
    parts = attribution.split_change(deltas, change)
    new_in = {s.key: s.outcome.inputs for s in now_total.components}
    old_in = {s.key: {i.key: i for i in s.outcome.inputs} for s in was_total.components}
    shown_parts = []
    for k in ALL_KEYS:
        moves = []
        for i in new_in[k]:
            old = old_in[k].get(i.key)
            b = None if old is None else old.value
            if b != i.value:
                moves.append((abs((i.value or Decimal(0)) - (b or Decimal(0))), i, b))
        moves.sort(key=lambda t: (-t[0], t[1].key))
        top = moves[:3]
        shown_parts.append(
            {
                "component_key": k.value,
                "delta": parts[k.value],
                "reason": _reason(top[0][1].label, top[0][1].unit, top[0][2], top[0][1].value)
                if top
                else None,
                "input_changes": [
                    {
                        "label": i.label,
                        "before": present.dec(b),
                        "after": present.dec(i.value),
                        "unit": i.unit,
                    }
                    for _, i, b in top
                ],
            }
        )
    return {**base, "change": change, "parts": shown_parts, "note": None}
