"""JSON for score, component and settings reference (contract openapi.yaml). Display rounding is
done here and only here: components and contributions to 1 decimal, the total to a whole number."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from pfm.health.application import compute as comp
from pfm.health.domain import scoring, summary
from pfm.health.domain.defaults import GUIDANCE_LABEL, TITLES
from pfm.health.domain.gaps import Gap
from pfm.health.domain.types import ALL_KEYS, Key, Scored, Settings, Total
from pfm.health.domain.unknown_reasons import message


def dec(value: Decimal | None, places: int | None = None) -> str | None:
    if value is None:
        return None
    if places is not None:
        value = scoring.round_half_up(value, places)
    return f"{value.normalize():f}" if value != 0 else "0"


def settings_ref(s: Settings) -> dict[str, Any]:
    return {
        "version_no": s.version_no,
        "effective_from": s.effective_from.isoformat(),
        "weights": {k.value: dec(s.weights[k]) for k in ALL_KEYS},
    }


def gap_json(g: Gap | None) -> dict[str, Any] | None:
    if g is None:
        return None
    return {
        "next_threshold": dec(g.next_threshold),
        "next_score": dec(g.next_score),
        "input_key": g.input_key,
        "change": dec(g.change),
        "change_unit": g.change_unit,
        "statement": g.statement,
    }


def component_json(s: Scored, contribution: Decimal | None, gap: Gap | None) -> dict[str, Any]:
    o = s.outcome
    return {
        "key": s.key.value,
        "title": TITLES[s.key],
        "status": s.status,
        "unknown_reason": o.unknown.value if o.unknown else None,
        "unknown_message": message(o.unknown) if o.unknown else None,
        "metric": dec(o.metric),
        "metric_unit": o.unit,
        "score": dec(s.score, 1),
        "weight_pct": dec(s.weight),
        "effective_weight_pct": dec(s.effective_weight, 2),
        "contribution": dec(contribution),
        "is_stale": bool(o.stale),
        "stale_accounts": [
            {
                "account_id": a.account_id,
                "name": a.name,
                "last_reconciled": a.last_reconciled.isoformat() if a.last_reconciled else None,
            }
            for a in o.stale
        ],
        "window": {"start": o.window[0].isoformat(), "end": o.window[1].isoformat()}
        if o.window
        else None,
        "notes": list(o.notes),
        "gap": gap_json(gap),
    }


def input_json(i: Any) -> dict[str, Any]:
    return {
        "key": i.key,
        "label": i.label,
        "value": dec(i.value),
        "unit": i.unit,
        "fact_status": i.fact_status,
        "source_module": i.source_module,
        "drill_down": i.drill_down,
        "as_of": i.as_of.isoformat() if i.as_of else None,
        "held_by_other": i.held_by_other,
    }


def score_json(
    total: Total,
    settings: Settings,
    q_as_of: Any,
    person: Any,
    basis: str,
    gaps: dict[Key, Gap],
    month_to_date: bool,
    facts_changed: bool = False,
) -> dict[str, Any]:
    shown = scoring.display_contributions(total)
    weakest = summary.weakest(total)
    return {
        "as_of": q_as_of.isoformat(),
        "is_month_to_date": month_to_date,
        "scope": {
            "kind": "household" if person is None else "member",
            "member_id": None if person is None else str(person),
            "basis": basis,
        },
        "status": total.status,
        "score": dec(total.score, 4),
        "score_display": total.score_display,
        "known_weight_pct": dec(total.known_weight),
        "completeness_label": summary.completeness_label(total),
        "weakest_component": weakest.value if weakest else None,
        "facts_changed": facts_changed,
        "settings": settings_ref(settings),
        "components": [
            component_json(s, shown.get(s.key), gaps.get(s.key)) for s in total.components
        ],
        "guidance_label": GUIDANCE_LABEL,
    }


def computed_json(c: comp.Computed, facts_changed: bool = False) -> dict[str, Any]:
    return score_json(
        c.total,
        c.settings,
        c.q.as_of,
        c.q.person,
        c.q.basis,
        c.gaps,
        c.is_month_to_date,
        facts_changed,
    )
