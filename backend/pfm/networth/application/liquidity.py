"""Liquidity tiers and available after dues (US4)."""

from __future__ import annotations

import datetime as dt
from typing import Any

from pfm.common import registry
from pfm.common.networth_contract import Due
from pfm.networth.application import presenters
from pfm.networth.application.balance_sheet import collected_for
from pfm.networth.application.collect import Collected
from pfm.networth.application.context import ViewContext
from pfm.networth.domain import liquidity as liq


def position(ctx: ViewContext, collected: Collected | None = None) -> liq.LiquidityPosition:
    got = collected_for(ctx, collected)
    source = registry.source("obligations")
    dues: list[Due] = []
    if source is not None:
        dues = source.dues(
            ctx.as_of, ctx.as_of + dt.timedelta(days=liq.DUES_WINDOW_DAYS), ctx.person
        )
    return liq.liquidity(got.at(ctx.as_of), dues, ctx.as_of, ctx.basis, ctx.person)


def liquidity(ctx: ViewContext, collected: Collected | None = None) -> dict[str, Any]:
    return presenters.liquidity_json(position(ctx, collected), ctx.as_of)
