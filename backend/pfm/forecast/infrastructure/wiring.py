"""Composition root: connects the forecast to the other modules at startup."""

from __future__ import annotations

import datetime as dt
from typing import Any


class ForecastHeadlineSource:
    """The six-month tile of the net-worth dashboard reads the forecast through the registry."""

    def headline(self, as_of: dt.date, months: int) -> Any:
        from pfm.common.networth_contract import ForecastHeadline
        from pfm.forecast.application import public, runs
        from pfm.forecast.application.errors import NoForecastYet

        try:
            position = public.six_month_position()
        except NoForecastYet:
            return None
        if position.net_worth is None:
            return None
        return ForecastHeadline(
            projected_net_worth=position.net_worth,
            projected_available_money=position.liquid_money,
            horizon_date=position.horizon,
            forecast_as_of=runs.current().as_of_date,
            assumptions_link="/forecast/assumptions",
        )


def register() -> None:
    from pfm.common import events, registry
    from pfm.forecast.application import ports, refresh, seed
    from pfm.forecast.infrastructure.adapters import default_ports
    from pfm.identity.application import membership
    from pfm.ledger.application.events import EntriesPosted

    ports.set_factory(default_ports)
    events.register(EntriesPosted, refresh.on_event)
    registry.register_source("forecast", ForecastHeadlineSource())
    membership.on_seed_forecast_history(seed.seed_household)
