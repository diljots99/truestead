"""Balance sheet and line drill-down (US1, US2)."""

from __future__ import annotations

from typing import Any

from pfm.common.networth_contract import Kind
from pfm.networth.application import errors, presenters
from pfm.networth.application.collect import Collected, collect
from pfm.networth.application.context import ViewContext
from pfm.networth.domain import balance_sheet as bs
from pfm.networth.domain import unknowns as unk

PAGE_SIZE = 50


def collected_for(ctx: ViewContext, collected: Collected | None = None) -> Collected:
    return collected or collect([ctx.as_of], None, ctx.acting_person)


def sheet(ctx: ViewContext, collected: Collected | None = None) -> bs.BalanceSheet:
    got = collected_for(ctx, collected)
    return bs.build(got.at(ctx.as_of), ctx.basis, ctx.person)


def balance_sheet(ctx: ViewContext, collected: Collected | None = None) -> dict[str, Any]:
    got = collected_for(ctx, collected)
    items = [i for i in got.at(ctx.as_of) if i.involves(ctx.person)]
    return presenters.balance_sheet_json(
        bs.build(got.at(ctx.as_of), ctx.basis, ctx.person),
        unk.unknown_items(items),
        got.unavailable,
    )


def unknowns(ctx: ViewContext, collected: Collected | None = None) -> list[dict[str, Any]]:
    got = collected_for(ctx, collected)
    items = [i for i in got.at(ctx.as_of) if i.involves(ctx.person)]
    return [presenters.unknown_json(u) for u in unk.unknown_items(items)]


def line_items(ctx: ViewContext, key: str, cursor: str | None) -> dict[str, Any]:
    got = collected_for(ctx)
    held = got.at(ctx.as_of)
    line = bs.find_line(bs.build(held, ctx.basis, ctx.person), key)
    if line is None:
        raise errors.UnknownLine("There is no such line on this balance sheet.")
    rows = sorted(
        bs.items_of_line(held, line, ctx.person), key=lambda i: (i.label.lower(), str(i.item_id))
    )
    try:
        start = int(cursor) if cursor else 0
    except ValueError as exc:
        raise errors.Problem("That page marker isn't valid.") from exc
    page = rows[start : start + PAGE_SIZE]
    more = start + PAGE_SIZE < len(rows)
    return {
        "next": str(start + PAGE_SIZE) if more else None,
        "line": presenters.line_json(line),
        "results": [presenters.item_json(i, ctx.basis, ctx.person) for i in page],
    }


__all__ = ["Kind", "balance_sheet", "line_items", "sheet", "unknowns"]
