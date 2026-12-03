"""The composed dashboard: every figure for one scope, basis and date, in one consistent read."""

from __future__ import annotations

from typing import Any

from pfm.common.clock import get_clock
from pfm.ledger.application import reporting_port
from pfm.networth.application import (
    balance_sheet,
    cash_flow,
    forecast,
    freshness,
    liquidity,
    presenters,
    view_marks,
)
from pfm.networth.application.collect import collect, not_yet_tracked
from pfm.networth.application.context import ViewContext, read_transaction


def dashboard(ctx: ViewContext, mark_viewed: bool = False) -> dict[str, Any]:
    key = ctx.key(f"asof:{ctx.as_of.isoformat()}")
    with read_transaction():
        got = collect([ctx.as_of], None, ctx.acting_person)
        since = view_marks.last_viewed(ctx.user_id, key)
        flow = cash_flow.current_month_flow(ctx)
        body = {
            "scope": ctx.scope.key,
            "basis": ctx.basis,
            "as_of": ctx.as_of.isoformat(),
            "is_past": ctx.is_past,
            "locked_through": presenters.iso(reporting_port.locked_through(ctx.as_of)),
            "generated_at": get_clock().now().isoformat(),
            "balance_sheet": balance_sheet.balance_sheet(ctx, got),
            "liquidity": liquidity.liquidity(ctx, got),
            "cash_flow": presenters.cash_flow_json(flow, flow.includes_uncategorised > 0),
            "freshness": freshness.freshness(ctx, got),
            "forecast": forecast.forecast_tile(ctx),
            "changed_since_viewed": [
                view_marks.change_json(c) for c in view_marks.changes_since(ctx.as_of, since)
            ],
            "not_yet_tracked": not_yet_tracked(got.covered),
        }
    if mark_viewed:
        view_marks.mark_viewed(ctx.user_id, key)
    return body
