"""Net worth history and the change explanation (US6)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from pfm.common.networth_contract import INVESTMENT_KINDS, Side
from pfm.networth.application import cash_flow, errors, presenters, view_marks
from pfm.networth.application.collect import collect
from pfm.networth.application.context import ViewContext, money
from pfm.networth.domain import balance_sheet as bs
from pfm.networth.domain import history as hist
from pfm.networth.domain.change_explanation import explain

MAX_POINTS = 120
BACK = {"month": 24, "quarter": 24, "year": 60}  # default months back


def _default_first(as_of: dt.date, granularity: str) -> dt.date:
    index = as_of.year * 12 + as_of.month - 1 - BACK[granularity]
    return dt.date(index // 12, index % 12 + 1, 1)


def history(
    ctx: ViewContext,
    granularity: str,
    first: dt.date | None,
    last: dt.date | None,
) -> dict[str, Any]:
    if granularity not in hist.GRANULARITIES:
        raise errors.Problem("Granularity is month, quarter or year.")
    end = min(last or ctx.as_of, ctx.as_of)
    start = first or _default_first(ctx.as_of, granularity)
    if start > end:
        raise errors.RangeReversed("from must not be after to.")
    dates = hist.period_ends(start, end, granularity)
    if not dates or dates[-1] != end:
        dates.append(end)  # today (or the chosen end) is always the last point
    if len(dates) > MAX_POINTS:
        raise errors.RangeTooLong("Ask for at most 120 points at a time.")
    got = collect(dates, None, ctx.acting_person)
    key = ctx.key(f"history:{granularity}")
    since = view_marks.last_viewed(ctx.user_id, key)
    changes = view_marks.changes_since(end, since)
    earliest_change = min((c.dated for c in changes), default=None)
    latest_ids = {i.item_id: i.label for i in got.at(dates[-1]) if i.involves(ctx.person)}
    points = []
    for day in dates:
        held = [i for i in got.at(day) if i.involves(ctx.person)]
        sheet = bs.build(got.at(day), ctx.basis, ctx.person)
        later = sorted(
            label for iid, label in latest_ids.items() if iid not in {i.item_id for i in held}
        )
        points.append(
            {
                "period_end": day.isoformat(),
                "assets": money(sheet.assets_total) if held else None,
                "liabilities": money(sheet.liabilities_total) if held else None,
                "net_worth": money(sheet.net_worth) if held else None,
                "nothing_recorded": not held,
                "incomplete": bool(later) or not sheet.complete,
                "incomplete_reason": "Accounts that start later: " + ", ".join(later)
                if later
                else ("Some items are unknown on this date" if not sheet.complete else None),
                "changed_since_viewed": earliest_change is not None and day >= earliest_change,
            }
        )
    return {
        "granularity": granularity,
        "points": points,
        "unavailable_sources": got.unavailable,
    }


def _net_worth_and_investments(ctx: ViewContext, items: list[Any]) -> tuple[Decimal, Decimal]:
    sheet = bs.build(items, ctx.basis, ctx.person)
    invested = sum(
        (
            a
            for i in items
            if i.side is Side.ASSET and i.kind in INVESTMENT_KINDS and i.involves(ctx.person)
            for a in [i.amount_for(ctx.basis, ctx.person)]
            if a is not None
        ),
        Decimal(0),
    )
    return sheet.net_worth, invested


def explanation(ctx: ViewContext, start: dt.date, end: dt.date) -> dict[str, Any]:
    if start > end:
        raise errors.PeriodReversed("The period must start before it ends.")
    if end > ctx.today:
        raise errors.FuturePeriod("Pick a period that has ended.")
    got = collect([start, end], None, ctx.acting_person)
    opening, inv_open = _net_worth_and_investments(ctx, got.at(start))
    closing, inv_close = _net_worth_and_investments(ctx, got.at(end))
    day_after = start + dt.timedelta(days=1)
    savings, invested, contributions = (
        cash_flow.range_savings(ctx, day_after, end)
        if day_after <= end
        else (Decimal(0), Decimal(0), Decimal(0))
    )
    value_change = (inv_close - inv_open) - (invested or Decimal(0)) - contributions
    result = explain(start, end, opening, closing, savings, value_change, [], invested is not None)
    return presenters.explanation_json(result)
