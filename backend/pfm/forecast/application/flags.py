"""Flag lifecycle and alerts (T057, research R8, R15).

A flag is identified by (account, kind, first breach date). A new run updates it, opens a new one,
or clears it when the projection no longer breaches. The F10 alert goes out once per flag when the
first breach is within the alert horizon, again only if the shortfall grew by more than the setting.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from pfm.common.clock import get_clock
from pfm.forecast.application import ports as ports_mod
from pfm.forecast.application import settings as settings_service
from pfm.forecast.domain.model import Flag, to_plain
from pfm.forecast.infrastructure import models

Key = tuple[str, str, dt.date]


def _key(row: models.BalanceFlag) -> Key:
    return (str(row.account_id), row.kind, row.first_breach_date)


def _apply(row: models.BalanceFlag, flag: Flag, run_id: Any) -> None:
    row.last_breach_date = flag.last_breach_date
    row.shortfall = flag.shortfall
    row.lowest_balance = flag.lowest_balance
    row.threshold = flag.threshold
    row.cause_source_ref = flag.cause_source_ref
    row.cause_label = flag.cause_label
    row.cause_amount = flag.cause_amount
    row.surplus_accounts = [
        {"account_id": a, "surplus": format(s, "f")} for a, s in flag.surplus_accounts
    ]
    row.suggestion = to_plain(flag.suggestion) if flag.suggestion else None
    row.last_seen_run_id = run_id


def sync(flags: tuple[Flag, ...], run_id: Any, as_of: dt.date) -> None:
    alerts = ports_mod.get().alerts
    cfg = settings_service.get()
    open_rows = {_key(r): r for r in models.BalanceFlag.objects.filter(state="open")}
    seen: set[Key] = set()
    for flag in flags:
        key = (flag.account_id, flag.kind, flag.first_breach_date)
        seen.add(key)
        row = open_rows.get(key)
        if row is None:
            row = models.BalanceFlag(
                account_id=flag.account_id,
                kind=flag.kind,
                first_breach_date=flag.first_breach_date,
                opened_run_id=run_id,
                last_breach_date=flag.last_breach_date,
                shortfall=flag.shortfall,
                lowest_balance=flag.lowest_balance,
                threshold=flag.threshold,
            )
        _apply(row, flag, run_id)
        within = (flag.first_breach_date - as_of).days <= cfg.alert_horizon_days
        grew = (
            row.alerted_shortfall is not None
            and flag.shortfall - row.alerted_shortfall > cfg.realert_shortfall_growth
        )
        if within and (row.alerted_shortfall is None or grew):
            if grew and row.alert_ref:
                alerts.clear_low_balance(row.alert_ref)
            ref = alerts.raise_low_balance(flag.account_id, flag.first_breach_date, flag.kind)
            row.alert_ref = ref
            row.alerted_shortfall = flag.shortfall
        row.save()
    for key, row in open_rows.items():
        if key in seen:
            continue
        if row.alert_ref:
            alerts.clear_low_balance(row.alert_ref)
        row.state = "cleared"
        row.cleared_at = get_clock().now()
        row.last_seen_run_id = run_id
        row.save()
