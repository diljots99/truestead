"""Adapters: the only goals code that knows a provider exists (research R2).

Each reads another module's `application` layer. A provider that is not built yet is bound to an
`Unavailable` stub, so the figure shows as Unknown, never zero (Principle I).
"""

from __future__ import annotations

from pfm.goals.application import ports as p


def default_ports() -> p.Ports:
    from pfm.goals.infrastructure.adapters.accounts import AccountsAdapter
    from pfm.goals.infrastructure.adapters.entries import EntryLookup
    from pfm.goals.infrastructure.adapters.flows import LedgerFlows
    from pfm.goals.infrastructure.adapters.holdings import HoldingsAdapter
    from pfm.goals.infrastructure.adapters.notifier import InAppNotifier
    from pfm.goals.infrastructure.adapters.spending import (
        LoanAndCardEmis,
        NetWorthSavings,
        SpendingAverage,
    )
    from pfm.goals.infrastructure.adapters.tiers import KindTiers

    return p.Ports(
        accounts=AccountsAdapter(),
        holdings=HoldingsAdapter(),
        tiers=KindTiers(),
        essential=SpendingAverage(),
        emi=LoanAndCardEmis(),
        flows=LedgerFlows(),
        savings=NetWorthSavings(),
        entries=EntryLookup(),
        notifier=InAppNotifier(),
    )
