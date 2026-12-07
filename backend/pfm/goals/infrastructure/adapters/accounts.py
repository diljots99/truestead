"""Accounts as goal sources, through the accounts application layer and its net-worth view.

Values are INR on the chosen basis with each holder's share; a foreign-currency account without a
published rate, or one with no known opening balance, is Unknown with its reason.
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from pfm.accounts.application import accounts as account_service
from pfm.accounts.application import deposits, holdings
from pfm.accounts.application.networth_adapter import AccountsContributor
from pfm.common.networth_contract import Kind, ValuedItem
from pfm.goals.application import ports as p
from pfm.goals.domain.types import ZERO, round_paisa
from pfm.identity.application.membership import owner_actor

HUNDRED = Decimal(100)


def split_by_share(value: Decimal, pcts: dict[uuid.UUID, Decimal]) -> dict[uuid.UUID, Decimal]:
    """Each holder's rupees from percentage shares; the rounding remainder goes to the largest."""
    if not pcts:
        return {}
    parts = {k: round_paisa(value * v / HUNDRED) for k, v in pcts.items()}
    largest = max(pcts, key=lambda k: (pcts[k], str(k)))
    parts[largest] += value - sum(parts.values(), ZERO)
    return parts


def _shares(item: ValuedItem, basis: str) -> dict[uuid.UUID, Decimal]:
    return {
        s.person_id: (s.legal_inr if basis == "legal" else s.responsibility_inr)
        for s in item.shares
    }


class AccountsAdapter:
    def values(
        self, ids: list[uuid.UUID], as_of: dt.date, basis: str
    ) -> dict[uuid.UUID, p.SourceValue]:
        items = {i.item_id: i for i in AccountsContributor().positions([as_of], None, None)[as_of]}
        actor = owner_actor()
        out: dict[uuid.UUID, p.SourceValue] = {}
        for account_id in ids:
            item = items.get(account_id)
            if item is None:
                out[account_id] = self._gone(account_id, as_of)
                continue
            contractual, maturity = None, None
            if item.kind in (Kind.FIXED_DEPOSIT, Kind.RECURRING_DEPOSIT) and actor is not None:
                terms = deposits.get_terms(actor, account_id)
                contractual = terms.rate_pct / HUNDRED
                maturity = terms.maturity_date
            out[account_id] = p.SourceValue(
                kind="account",
                id=account_id,
                label=item.label,
                last4=item.label[-4:] if "····" in item.label else None,
                value_inr=item.value_inr,
                unknown_reason=item.unknown_reason.value if item.unknown_reason else None,
                shares=_shares(item, basis),
                as_of=item.valuation_date,
                fact_status=item.fact_status.value,
                asset_type="cash_savings",
                contractual_rate=contractual,
                maturity_date=maturity,
                fx_rate_date=item.fx_rate_date,
            )
        return out

    def _gone(self, account_id: uuid.UUID, as_of: dt.date) -> p.SourceValue:
        actor = owner_actor()
        state = "closed"
        label = "Closed account"
        if actor is not None:
            try:
                account = account_service.get_account(actor, account_id)
                label = account.nickname
                state = "closed" if account.close_date and account.close_date <= as_of else "live"
            except Exception:
                state = "closed"
        return p.SourceValue(
            kind="account",
            id=account_id,
            label=label,
            value_inr=None,
            unknown_reason="account_closed" if state == "closed" else "not_available",
            state=state,
        )

    def share_of(self, person_id: uuid.UUID, account_id: uuid.UUID, as_of: dt.date) -> Decimal:
        best = ZERO
        for share in holdings.shares_for(account_id, as_of):
            if share.person_id == person_id:
                best = max(best, share.legal_pct, share.responsibility_pct or ZERO)
        return best / HUNDRED
