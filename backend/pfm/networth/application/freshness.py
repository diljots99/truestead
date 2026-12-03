"""Freshness: stale accounts, "complete to" and the uncategorised count (US3)."""

from __future__ import annotations

from typing import Any

from pfm.ledger.application import reporting_port
from pfm.networth.application import presenters, settings
from pfm.networth.application.balance_sheet import collected_for
from pfm.networth.application.collect import Collected
from pfm.networth.application.context import ViewContext
from pfm.networth.domain import freshness as fresh


def compute(ctx: ViewContext, collected: Collected | None = None) -> tuple[fresh.Freshness, int]:
    got = collected_for(ctx, collected)
    items = [i for i in got.at(ctx.as_of) if i.involves(ctx.person)]
    result = fresh.freshness(items, ctx.as_of, settings.stale_after_days())
    return result, reporting_port.uncategorised_line_count(ctx.as_of)


def freshness(ctx: ViewContext, collected: Collected | None = None) -> dict[str, Any]:
    result, uncategorised = compute(ctx, collected)
    return presenters.freshness_json(result, uncategorised)
