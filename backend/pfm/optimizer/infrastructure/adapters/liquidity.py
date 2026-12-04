"""LiquidityTiers and DueAmounts ports over F07's liquidity position (net worth dashboard)."""

from __future__ import annotations

import datetime as dt

from pfm.identity.application.membership import Actor
from pfm.networth.application import context, liquidity
from pfm.optimizer.domain.model import Dues, Liquidity


def _position(actor: Actor, as_of: dt.date):  # type: ignore[no-untyped-def]
    ctx = context.build_context(actor, None, None, as_of)
    return liquidity.position(ctx)


class LiquidityTiers:
    def liquidity(
        self, actor: Actor, as_of: dt.date, source_account_ids: tuple[str, ...]
    ) -> Liquidity:
        p = _position(actor, as_of)
        unknown = p.immediately_available.unknown_count + p.accessible_with_notice.unknown_count
        return Liquidity(
            available_now=p.immediately_available.amount,
            accessible_with_notice=p.accessible_with_notice.amount,
            source_account_ids=source_account_ids,
            status="current",
            reason=f"{unknown} items without a value are left out." if unknown else None,
        )


class DueAmounts:
    def dues(self, actor: Actor, as_of: dt.date) -> Dues:
        p = _position(actor, as_of)
        missing = len(p.dues_unknown)
        return Dues(
            amount=p.dues_total,
            items=tuple((d.id, d.due_date, d.amount) for d in p.dues),
            reason=f"{missing} dues without an amount are not included." if missing else None,
        )
