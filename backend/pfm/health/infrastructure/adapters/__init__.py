"""Adapters: the only code that knows a provider exists (research R2). Real ones read the other
modules' application layers; the rest are stubs that answer Unknown until the provider ships."""

from __future__ import annotations

from pfm.health.application import ports as p


def default_ports() -> p.Ports:
    from pfm.health.infrastructure.adapters import stubs
    from pfm.health.infrastructure.adapters.cards import CardsUtilisation
    from pfm.health.infrastructure.adapters.debt import LoanAndCardEmis
    from pfm.health.infrastructure.adapters.networth import (
        NetWorthAssets,
        NetWorthCashFlow,
        NetWorthFreshness,
        NetWorthLiquidity,
    )

    return p.Ports(
        cash_flow=NetWorthCashFlow(),
        liquidity=NetWorthLiquidity(),
        assets=NetWorthAssets(),
        debt=LoanAndCardEmis(),
        essential=stubs.NoEssentialMarking(),
        freshness=NetWorthFreshness(),
        card_utilisation=CardsUtilisation(),
        insurance=stubs.NoInsurance(),
        credit_score=stubs.NoCreditScore(),
        goals=stubs.NoGoals(),
    )
