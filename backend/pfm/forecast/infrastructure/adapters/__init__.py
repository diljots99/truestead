"""Real adapters over other modules' application layers; null adapters where none exists."""

from __future__ import annotations

from pfm.forecast.application import ports


def default_ports() -> ports.Ports:
    from pfm.forecast.infrastructure.adapters import (
        accounts,
        actuals,
        ledger,
        networth,
        obligations,
    )

    return ports.Ports(
        accounts=accounts.Accounts(),
        sources=[ledger.LedgerIncome(), obligations.Obligations(), ports.NullItems("investments")],
        spend=ports.NullSpend(),
        candidates=ports.NullCandidates(),
        ledger_write=ledger.LedgerWrite(),
        worth=networth.Worth(),
        actuals=actuals.Actuals(),
        alerts=ports.NullAlerts(),
    )
