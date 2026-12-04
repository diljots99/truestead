"""Accounts adapter: liquid accounts, balances and shares, through `pfm.accounts.application`.

Limits of what F02 exposes today (tracked as T131): no reconciled-through date, no cash count and
no exchange rates. The date of the newest posting stands in for both dates, and a foreign-currency
account has no rate, so it is left out of the INR total with a warning.
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from pfm.accounts.application import obligation_port, report_port
from pfm.forecast.domain.model import AccountState


class Accounts:
    def accounts(self, person_id: uuid.UUID | None, as_of: dt.date) -> list[AccountState]:
        out = []
        for classified in sorted(report_port.classify().values(), key=lambda c: c.name):
            if classified.report_class != "cash":
                continue
            fid = classified.financial_account_id
            info = obligation_port.balance_as_of(fid, as_of)
            legal, responsibility = self._shares(fid, as_of, person_id)
            is_cash = obligation_port.is_cash_account(classified.ledger_account_id)
            out.append(
                AccountState(
                    id=str(fid),
                    name=classified.name,
                    currency=classified.currency,
                    balance=info.balance,
                    as_of=info.as_of,
                    fact_status="verified" if info.as_of == as_of else "derived",
                    legal_share=legal,
                    responsibility_share=responsibility,
                    rate_to_inr=Decimal(1) if classified.currency == "INR" else None,
                    is_cash=is_cash,
                    reconciled_through=None if is_cash else info.as_of,
                    last_cash_count=info.as_of if is_cash else None,
                )
            )
        return out

    @staticmethod
    def _shares(
        fid: uuid.UUID, as_of: dt.date, person: uuid.UUID | None
    ) -> tuple[Decimal, Decimal]:
        rows = report_port.responsibility_shares_as_of(fid, as_of)
        if person is None or not rows:
            return Decimal(1), Decimal(1)
        mine = next((r for r in rows if r.person_id == person), None)
        if mine is None:
            return Decimal(0), Decimal(0)
        return mine.legal_pct / 100, mine.responsibility_pct / 100

    def visible_ids(self, actor: Any) -> set[str]:
        return {str(i) for i in obligation_port.visible_ids(actor)}
