"""ForecastLowPath port over F11's current run: the 90-day low path of the source accounts and
the 12-month surplus. Reads only; an absent forecast is "not checked", never zero."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from pfm.forecast.application import ports as forecast_ports
from pfm.forecast.application import runs
from pfm.forecast.application.errors import NoForecastYet
from pfm.identity.application.membership import Actor
from pfm.optimizer.domain.model import Forecast, LowPoint

HORIZON_DAYS = 90
MONTHS = 12


class ForecastLowPath:
    def forecast(
        self, actor: Actor, as_of: dt.date, source_account_ids: tuple[str, ...]
    ) -> Forecast:
        try:
            run = runs.current()
            result = runs.replay(run)
            snapshot, _ = runs.snapshot_of(run)
        except NoForecastYet as exc:
            return Forecast("unchecked", reason=str(exc.detail))
        visible = forecast_ports.get().accounts.visible_ids(actor)
        wanted = set(source_account_ids) & visible if source_account_ids else visible
        accounts = {a.id: a for a in snapshot.accounts if a.id in wanted}
        total: dict[dt.date, Decimal] = {}
        floor: dict[dt.date, Decimal] = {}
        end = as_of + dt.timedelta(days=HORIZON_DAYS)
        for row in result.balances:
            if row.series != "account" or row.account_id not in accounts:
                continue
            if row.granularity != "day" or not as_of <= row.day <= end:
                continue
            total[row.day] = total.get(row.day, Decimal(0)) + row.low
            floor[row.day] = floor.get(row.day, Decimal(0)) + accounts[row.account_id].minimum_on(
                row.day
            )
        path = tuple(LowPoint(d, total[d], floor[d]) for d in sorted(total))
        surplus = tuple(
            (dt.date.fromisoformat(m.month + "-01"), m.disposable)
            for m in result.disposable[:MONTHS]
        )
        if not path:
            return Forecast("unchecked", reason="The forecast has no balances for these accounts.")
        return Forecast(
            "checked", path, surplus, result.disposable[0].disposable if result.disposable else None
        )
