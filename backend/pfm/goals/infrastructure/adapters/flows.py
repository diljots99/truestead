"""Monthly contribution and growth per source (research R6, OQ-4).

Accounts: every posted movement is a contribution except interest credits, which are growth.
Holdings: purchases less sales at cost are contributions; no market-change history is kept by the
holdings interface, so a holding reports Unavailable and its months show as Unknown rather than 0.
"""

from __future__ import annotations

import calendar
import datetime as dt
import uuid
from decimal import Decimal

from pfm.accounts.application import accounts as account_service
from pfm.goals.application import ports as p
from pfm.identity.application.membership import owner_actor
from pfm.ledger.application import accounts_port

ZERO = Decimal(0)


def _bounds(months: list[str]) -> tuple[dt.date, dt.date]:
    first, last = min(months), max(months)
    y, m = int(last[:4]), int(last[5:])
    return dt.date(int(first[:4]), int(first[5:]), 1), dt.date(y, m, calendar.monthrange(y, m)[1])


class LedgerFlows:
    def account_flows(
        self, account_ids: list[uuid.UUID], months: list[str]
    ) -> dict[uuid.UUID, dict[str, p.Flow]] | p.Unavailable:
        actor = owner_actor()
        if actor is None or not months:
            return p.Unavailable("no_owner")
        start, end = _bounds(months)
        out: dict[uuid.UUID, dict[str, p.Flow]] = {}
        for account_id in account_ids:
            account = account_service.get_account(actor, account_id)
            per: dict[str, p.Flow] = {m: p.Flow(ZERO, ZERO) for m in months}
            for line in accounts_port.lines_in_range(account.ledger_account_id, start, end):
                key = f"{line.entry_date.year:04d}-{line.entry_date.month:02d}"
                if key not in per:
                    continue
                signed = line.amount.amount if line.side == "D" else -line.amount.amount
                is_interest = line.entry_kind == "income" and "interest" in line.description.lower()
                current = per[key]
                per[key] = (
                    p.Flow(current.contribution, current.growth + signed)
                    if is_interest
                    else p.Flow(current.contribution + signed, current.growth)
                )
            out[account_id] = per
        return out

    def holding_flows(
        self, holding_ids: list[uuid.UUID], months: list[str]
    ) -> dict[uuid.UUID, dict[str, p.Flow]] | p.Unavailable:
        return p.Unavailable("holding_flows_not_published")
