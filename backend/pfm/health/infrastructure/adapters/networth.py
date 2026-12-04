"""Adapters over the net worth dashboard's application layer (010): cash flow, liquidity tiers,
assets and reconciliation freshness. Health never recomputes these (Principle I)."""

from __future__ import annotations

from decimal import Decimal

from pfm.common.networth_contract import INVESTMENT_KINDS, Side
from pfm.health.application import ports as p
from pfm.health.domain.types import Reason, StaleAccount, Unknown
from pfm.identity.application.membership import Actor
from pfm.networth.application import balance_sheet, cash_flow, collect, freshness, liquidity
from pfm.networth.application.context import ViewContext, build_context


def view_context(q: p.Query) -> ViewContext:
    actor = Actor(q.user_id, "owner" if q.is_owner else "member", q.actor_person)
    scope = "household" if q.person is None else str(q.person)
    return build_context(actor, scope, q.basis, q.as_of)


class NetWorthCashFlow:
    def monthly(self, q: p.Query, months: list[str]) -> list[p.MonthFlow] | Unknown:
        ctx = view_context(q)
        out = []
        for month in months:
            flow = cash_flow.month_detail(ctx, month, detail=False)
            out.append(p.MonthFlow(month, flow.income, flow.expenses, flow.includes_uncategorised))
        return out


class NetWorthLiquidity:
    def tiers(self, q: p.Query) -> p.Tiers | Unknown:
        ctx = view_context(q)
        got = balance_sheet.collected_for(ctx)
        if got.unavailable:
            return Unknown(Reason.PROVIDER_NOT_AVAILABLE)
        pos = liquidity.position(ctx, got)
        other = any(i.held_in_other_name for i in got.at(ctx.as_of) if i.involves(ctx.person))
        return p.Tiers(
            pos.immediately_available.amount,
            pos.accessible_with_notice.amount,
            pos.immediately_available.unknown_count + pos.accessible_with_notice.unknown_count,
            other,
        )


class NetWorthAssets:
    def totals(self, q: p.Query) -> p.Assets | Unknown:
        ctx = view_context(q)
        got = balance_sheet.collected_for(ctx)
        if got.unavailable:
            return Unknown(Reason.PROVIDER_NOT_AVAILABLE)
        items = [i for i in got.at(ctx.as_of) if i.side is Side.ASSET and i.involves(ctx.person)]
        zero = Decimal(0)
        amounts = [(i, i.amount_for(ctx.basis, ctx.person)) for i in items]
        total = sum((a for _, a in amounts if a is not None), zero)
        invested = sum(
            (a for i, a in amounts if a is not None and i.kind in INVESTMENT_KINDS), zero
        )
        unvalued = sum(1 for i, a in amounts if a is None and i.kind in INVESTMENT_KINDS)
        return p.Assets(
            total,
            invested,
            unvalued,
            tuple(collect.not_yet_tracked(got.covered)),
            any(i.held_in_other_name for i in items),
        )


class NetWorthFreshness:
    def stale_accounts(self, q: p.Query, days: int = 35) -> list[StaleAccount]:
        result, _ = freshness.compute(view_context(q))
        return [
            StaleAccount(s.item_id, s.label, s.last_reconciled_through)
            for s in result.stale_accounts
        ]
