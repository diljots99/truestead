"""Weights, partial scaling and rounding (research R5). An unknown never becomes a score of 0."""

from __future__ import annotations

from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal

from pfm.health.domain import bands
from pfm.health.domain.attribution import split_change
from pfm.health.domain.types import Key, Outcome, Scored, Settings, Total

HUNDRED = Decimal(100)
MIN_KNOWN_WEIGHT = Decimal(50)


def round_half_up(value: Decimal, places: int) -> Decimal:
    return value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def score(outcomes: Sequence[Outcome], settings: Settings) -> Total:
    """Band score per known component; weighted total scaled to the known weight."""
    staged: list[tuple[Outcome, Decimal, Decimal | None]] = []
    for o in outcomes:
        weight = settings.weights[o.key]
        component = None if o.metric is None else bands.score_for(settings.bands[o.key], o.metric)
        staged.append((o, weight, component))
    known_weight = sum((w for _, w, s in staged if w > 0 and s is not None), Decimal(0))
    status = (
        "complete"
        if known_weight == HUNDRED
        else "partial"
        if known_weight >= MIN_KNOWN_WEIGHT
        else "none"
    )
    total: Decimal | None = None
    out: list[Scored] = []
    if status != "none":
        total = Decimal(0)
    for o, weight, component in staged:
        if weight == 0:
            out.append(Scored(o.key, "not_weighted", o, weight))
        elif component is None:
            out.append(Scored(o.key, "unknown", o, weight))
        else:
            effective = weight / known_weight * HUNDRED
            contribution = component * weight / known_weight
            out.append(Scored(o.key, "known", o, weight, component, effective, contribution))
            if total is not None:
                total += contribution
    display = None if total is None else int(round_half_up(total, 0))
    return Total(status, known_weight, total, display, tuple(out))


def display_contributions(total: Total) -> dict[Key, Decimal]:
    """Contributions to 1 decimal, nudged by largest remainder so they sum to the total's own
    1-decimal rounding (Q9)."""
    known = {
        s.key: (s.contribution or Decimal(0)) * 10
        for s in total.components
        if s.contribution is not None
    }
    if total.score is None or not known:
        return {}
    parts = split_change(known, int(round_half_up(total.score, 1) * 10))
    return {k: Decimal(v) / 10 for k, v in parts.items()}
