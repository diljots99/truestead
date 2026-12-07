"""Obligations adapter: bills, EMIs, card bills, subscriptions and premiums that F10 tracks.

F10 already aggregates loan EMIs and card bills with their paying account, so this one source
covers them. The principal and interest split of an EMI is not exposed yet, so an EMI counts in
full as an expense (conservative; tracked as T131).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from pfm.common.clock import household_today
from pfm.forecast.domain.model import ZERO, AccountState, ExpectedItem, q2
from pfm.identity.application.membership import current_tenant, owner_actor
from pfm.obligations.application import read_model, upcoming

OPEN = ("expected", "received", "overdue", "partly_paid")
SOURCE_KIND = {"emi": "emi", "card_bill": "card_bill"}
PERIOD_MONTHS = {"quarterly": 3, "half_yearly": 6, "yearly": 12}


def _money(value: Any) -> Decimal | None:
    return None if value is None else Decimal(value["amount"])


class Obligations:
    name = "obligations"
    available = True

    def items(
        self, as_of: dt.date, end: dt.date, accounts: list[AccountState]
    ) -> list[ExpectedItem]:
        actor = owner_actor()
        if actor is None:
            return []
        today = household_today(current_tenant().time_zone)
        occurrences = list(upcoming.candidates(actor, today, (end - today).days))
        rows = read_model.summaries(occurrences, today)
        known = {a.id for a in accounts}
        out = []
        for occ, row in zip(occurrences, rows, strict=True):
            account = occ.terms.paying_account_id
            if row["status"] not in OPEN or account is None or str(account) not in known:
                continue
            amount = _money(row["remainder"]) or _money(row["amount"])
            low = high = None
            exactness = "exact"
            if amount is None and row["recent_range"]:
                low, high = _money(row["recent_range"]["low"]), _money(row["recent_range"]["high"])
                assert low is not None and high is not None
                amount, exactness = q2((low + high) / 2), "estimated"
            kind = occ.obligation.kind
            out.append(
                ExpectedItem(
                    date=occ.due_date,
                    account_id=str(account),
                    direction="out",
                    amount=amount,
                    low=low,
                    high=high,
                    exactness=exactness,
                    source_kind=SOURCE_KIND.get(kind, "obligation"),
                    source_ref=f"obligation:{occ.obligation_id}",
                    label=occ.obligation.payee_label,
                    commitment_class="other" if kind == "other" else "committed",
                    expense_amount=ZERO if kind == "card_bill" or amount is None else amount,
                    period_months=(
                        occ.terms.interval_n
                        if occ.terms.schedule_kind == "every_n_months" and occ.terms.interval_n
                        else PERIOD_MONTHS.get(occ.terms.schedule_kind, 1)
                    ),
                )
            )
        return out
