"""Liquidity tiers (F07): which tier a source sits in, from the kind of money it is.

The net-worth module classifies kinds the same way; goals reads the account's and holding's kind
and applies the same mapping here because the dashboard exposes totals, not a per-item tier.
Pledged or locked money is not eligible for an emergency fund.
"""

from __future__ import annotations

import datetime as dt
import uuid

from pfm.accounts.application.networth_adapter import AccountsContributor
from pfm.common.networth_contract import Kind
from pfm.goals.application import ports as p
from pfm.goals.domain.types import Tier
from pfm.identity.application.membership import owner_actor
from pfm.investments.application import public

_IMMEDIATE = {Kind.BANK_ACCOUNT, Kind.CASH, Kind.WALLET}
_NOTICE = {Kind.FIXED_DEPOSIT, Kind.RECURRING_DEPOSIT, Kind.LIQUID_FUND}

HOLDING_TIER = {
    "mutual_fund": Tier.NONE,
    "stock": Tier.NONE,
    "etf": Tier.NONE,
    "ppf": Tier.LOCKED,
    "epf": Tier.LOCKED,
    "nps": Tier.LOCKED,
    "sgb": Tier.LOCKED,
}


class KindTiers:
    def tiers(self, refs: list[p.Ref], as_of: dt.date) -> dict[p.Ref, Tier]:
        out: dict[p.Ref, Tier] = {}
        items = {i.item_id: i for i in AccountsContributor().positions([as_of], None, None)[as_of]}
        held = None
        for kind, ref in refs:
            if kind == "account":
                item = items.get(ref)
                if item is None:
                    out[(kind, ref)] = Tier.NONE
                elif item.kind in _IMMEDIATE:
                    out[(kind, ref)] = Tier.AVAILABLE_NOW
                elif item.kind in _NOTICE:
                    out[(kind, ref)] = Tier.ACCESSIBLE_WITH_NOTICE
                else:
                    out[(kind, ref)] = Tier.NONE
                continue
            if held is None:
                actor = owner_actor()
                rows = public.holding_valuations(actor, as_of)["holdings"] if actor else []
                held = {uuid.UUID(r["id"]): r for r in rows}
            row = held.get(ref)
            tier = Tier.NONE
            if row is not None:
                tier = (
                    Tier.LOCKED if row.get("pledged") else HOLDING_TIER.get(row["kind"], Tier.NONE)
                )
                if row["kind"] == "liquid_fund":
                    tier = Tier.ACCESSIBLE_WITH_NOTICE
            out[(kind, ref)] = tier
        return out
