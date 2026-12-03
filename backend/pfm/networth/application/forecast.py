"""The six-month tile: a labelled projection, or why it is not available (US8)."""

from __future__ import annotations

from typing import Any

from pfm.common import registry
from pfm.networth.application import presenters
from pfm.networth.application.context import ViewContext, money_required

HORIZON_MONTHS = 6


def forecast_tile(ctx: ViewContext) -> dict[str, Any] | None:
    """None on past dates (the tile is hidden). Never part of any total."""
    if ctx.is_past:
        return None
    source = registry.source("forecast")
    if source is None:
        return {"available": False, "reason": "forecast_not_built", "projection": False}
    headline = source.headline(ctx.as_of, HORIZON_MONTHS)
    if headline is None:
        return {"available": False, "reason": "no_forecast_yet", "projection": False}
    return {
        "available": True,
        "reason": None,
        "projection": True,
        "projected_net_worth": money_required(headline.projected_net_worth),
        "projected_available_money": money_required(headline.projected_available_money),
        "horizon_date": presenters.iso(headline.horizon_date),
        "forecast_as_of": presenters.iso(headline.forecast_as_of),
        "assumptions_link": headline.assumptions_link or None,
    }
