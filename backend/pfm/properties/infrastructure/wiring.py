"""Composition root: binds the ports that have a real adapter on main."""

from __future__ import annotations


def register() -> None:
    from pfm.properties.application import ports
    from pfm.properties.infrastructure.adapters.assets import AssetAdapter
    from pfm.properties.infrastructure.adapters.ledger import LedgerAdapter, ReportingAdapter
    from pfm.properties.infrastructure.adapters.obligations import ObligationsAdapter

    ports.bind("asset", AssetAdapter())
    ports.bind("ledger", LedgerAdapter())
    ports.bind("reporting", ReportingAdapter())
    ports.bind("obligations", ObligationsAdapter())
