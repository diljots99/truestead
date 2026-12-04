"""Gap to the next band, as arithmetic on one input (research R9, Q13). Never a recommendation."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_CEILING, Decimal

from pfm.health.domain.gap_templates import statement
from pfm.health.domain.scoring import round_half_up
from pfm.health.domain.types import LOWER_IS_BETTER, BandPoint, Key, Scored


@dataclass(frozen=True)
class Gap:
    next_threshold: Decimal
    next_score: Decimal
    input_key: str
    change: Decimal
    change_unit: str
    statement: str


def next_point(
    key: Key, points: Sequence[BandPoint], metric: Decimal, score: Decimal
) -> BandPoint | None:
    """Nearest point in the improving direction that scores higher. At a threshold exactly the
    point itself counts as reached, so the next one beyond it is used."""
    if key in LOWER_IS_BETTER:
        ahead = [p for p in reversed(points) if p.threshold < metric and p.score > score]
    else:
        ahead = [p for p in points if p.threshold > metric and p.score > score]
    return ahead[0] if ahead else None


def _change(key: Key, t: Decimal, m: Decimal, b: dict[str, Decimal]) -> tuple[str, Decimal, str]:
    zero = Decimal(0)
    if key is Key.SAVINGS:
        return "net_savings_monthly", max((t - m) * b["income_monthly"], zero), "inr"
    if key is Key.DEBT:
        return "emi_monthly", max((m - t) * b["income_monthly"], zero), "inr"
    if key is Key.LIQUIDITY:
        return "available_now", max(t * b["monthly_costs"] - b["liquid_total"], zero), "inr"
    if key is Key.INVESTMENTS:
        return "investments_value", max(t * b["total_assets"] - b["investments"], zero), "inr"
    if key is Key.CREDIT_UTILISATION:
        return "card_balance", max((m - t) * b["limit"], zero), "inr"
    if key is Key.INSURANCE_COVER:
        return "cover", max((t - m) * b["target"], zero), "inr"
    if key is Key.CREDIT_SCORE:
        return "score", max(t - m, zero), "points"
    needed = (t * b["active"] - b["on_track"]).to_integral_value(rounding=ROUND_CEILING)
    return "goals_on_track", max(needed, zero), "count"


def gap(scored: Scored, points: Sequence[BandPoint]) -> Gap | None:
    if scored.status != "known" or scored.score is None or scored.outcome.metric is None:
        return None
    m = scored.outcome.gap_basis.get("metric", scored.outcome.metric)
    nxt = next_point(scored.key, points, m, scored.score)
    if nxt is None:
        return None
    input_key, change, unit = _change(scored.key, nxt.threshold, m, scored.outcome.gap_basis)
    change = round_half_up(change, 2)
    return Gap(
        nxt.threshold,
        nxt.score,
        input_key,
        change,
        unit,
        statement(scored.key, nxt.threshold, change),
    )
