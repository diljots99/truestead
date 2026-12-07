"""Holdings as goal sources, through the investments public interface (F06).

A holding counts at market value (INR) with its valuation date; cost is shown beside it. A
holding with no price is Unknown. A closed holding reports state sold.
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from pfm.goals.application import ports as p
from pfm.goals.infrastructure.adapters.accounts import HUNDRED, split_by_share
from pfm.identity.application.membership import owner_actor
from pfm.investments.application import public

CLASS_TO_ASSET = {
    "equity": "equity",
    "hybrid": "hybrid",
    "debt": "debt",
    "gold": "gold_silver",
    "silver": "gold_silver",
    "gold_silver": "gold_silver",
    "crypto": "crypto",
    "retirement": "retirement",
    "cash": "cash_savings",
}


def _amount(money: dict[str, str] | None) -> Decimal | None:
    return None if money is None else Decimal(money["amount"])


class HoldingsAdapter:
    def _ledger_ids(self) -> dict[uuid.UUID, uuid.UUID]:
        return {h["id"]: h["ledger_account_id"] for h in public.report_holdings()}

    def values(
        self, ids: list[uuid.UUID], as_of: dt.date, basis: str
    ) -> dict[uuid.UUID, p.SourceValue] | p.Unavailable:
        actor = owner_actor()
        if actor is None:
            return p.Unavailable("no_owner")
        wanted = {str(i): i for i in ids}
        ledger = self._ledger_ids()
        out: dict[uuid.UUID, p.SourceValue] = {}
        for row in public.holding_valuations(actor, as_of)["holdings"]:
            ref = wanted.get(row["id"])
            if ref is None:
                continue
            native = _amount(row["value"])
            value = _amount(row["value_inr"]) if row["value_inr"] else native
            if row["currency"] != "INR" and row["value_inr"] is None:
                value = None
            pcts: dict[uuid.UUID, Decimal] = {}
            if value is not None and ledger.get(ref):
                for person, legal, resp in public.holder_shares(ledger[ref], as_of):
                    pcts[person] = (
                        legal if basis == "legal" else (resp if resp is not None else legal)
                    )
            out[ref] = p.SourceValue(
                kind="holding",
                id=ref,
                label=row["display_name"],
                last4=row["last4"],
                value_inr=value,
                unknown_reason=None if value is not None else "no_published_price",
                shares=split_by_share(value, pcts) if value is not None else {},
                as_of=dt.date.fromisoformat(row["value_date"]) if row["value_date"] else None,
                fact_status=row["value_status"] if value is not None else "Unknown",
                cost_inr=_amount(row["cost_inr"]) if row["cost_inr"] else _amount(row["cost"]),
                asset_type=CLASS_TO_ASSET.get(row["asset_class"], row["asset_class"]),
                state="live" if row["state"] == "active" else "sold",
            )
        return out

    def share_of(self, person_id: uuid.UUID, holding_id: uuid.UUID, as_of: dt.date) -> Decimal:
        ledger = self._ledger_ids().get(holding_id)
        if ledger is None:
            return Decimal(0)
        best = Decimal(0)
        for person, legal, resp in public.holder_shares(ledger, as_of):
            if person == person_id:
                best = max(best, legal, resp or Decimal(0))
        return best / HUNDRED
