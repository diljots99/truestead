"""Builds the engine's input from the ports and the household's own plans (T018, T077).

One call per port per run. A source that is not available is listed as "not yet tracked" and
contributes nothing: never zero (research R4).
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import uuid
from decimal import Decimal

from pfm.forecast.application import ports as ports_mod
from pfm.forecast.application import settings as settings_service
from pfm.forecast.domain import calendar
from pfm.forecast.domain.model import (
    AccountState,
    ExpectedItem,
    Parameters,
    Snapshot,
)
from pfm.forecast.infrastructure import models

SOURCE_LABELS = {
    "ledger": "Recurring income",
    "obligations": "Bills and obligations",
    "cards": "Credit card bills",
    "loans": "Loan EMIs",
    "investments": "SIPs and maturities",
}


def planned_items(
    rows: list[models.PlannedItem], as_of: dt.date, end: dt.date, tracked: set[str]
) -> list[ExpectedItem]:
    out: list[ExpectedItem] = []
    for row in rows:
        account = str(row.account_id)
        if account not in tracked:
            continue
        low = row.low_amount
        high = row.high_amount
        estimated = low is not None or high is not None
        start = as_of - dt.timedelta(days=31)
        for day in calendar.recurrence_dates(
            row.first_date, row.recurrence, start, end, row.end_date
        ):
            out.append(
                ExpectedItem(
                    date=day,
                    account_id=account,
                    direction=row.direction,
                    amount=row.amount,
                    source_kind=row.source_kind,
                    source_ref=f"planned:{row.id}",
                    label=row.name,
                    low=low if low is not None else row.amount,
                    high=high if high is not None else row.amount,
                    exactness="estimated" if estimated else "exact",
                    commitment_class=row.commitment_class,
                    expense_amount=row.expense_amount if row.direction == "out" else Decimal(0),
                    income_amount=row.amount if row.direction == "in" else Decimal(0),
                    period_months={"quarterly": 3, "yearly": 12}.get(row.recurrence, 1),
                )
            )
    return out


def build(
    as_of: dt.date,
    person_id: uuid.UUID | None = None,
    parameters: Parameters | None = None,
    extra_items: list[ExpectedItem] | None = None,
) -> Snapshot:
    ports = ports_mod.get()
    params = parameters or settings_service.parameters()
    end = calendar.add_months(as_of, params.total_months)
    accounts: list[AccountState] = ports.accounts.accounts(person_id, as_of)
    versions: dict[str, list[tuple[dt.date, Decimal]]] = {}
    for m in models.AccountMinimum.objects.order_by("effective_from"):
        versions.setdefault(str(m.account_id), []).append((m.effective_from, m.minimum))
    accounts = [dataclasses.replace(a, minimums=tuple(versions.get(a.id, ()))) for a in accounts]
    tracked = {a.id for a in accounts if a.balance is not None}

    items: list[ExpectedItem] = []
    not_tracked: list[str] = []
    for source in ports.sources:
        if source.available:
            items.extend(source.items(as_of, end, accounts))
        else:
            not_tracked.append(SOURCE_LABELS.get(source.name, source.name))
    items.extend(
        planned_items(
            list(models.PlannedItem.objects.filter(scenario__isnull=True, state="active")),
            as_of,
            end,
            tracked,
        )
    )
    items.extend(extra_items or [])

    spend = ports.spend.entries(as_of, params.spend_history_months) if ports.spend.available else []
    if not ports.spend.available:
        not_tracked.append("Spending history")
    included = tuple(str(o.entry_id) for o in models.OutlierDecision.objects.filter(include=True))
    worth = ports.worth
    return Snapshot(
        as_of=as_of,
        accounts=tuple(accounts),
        items=tuple(items),
        spend_entries=tuple(spend),
        included_outliers=included,
        not_tracked=tuple(sorted(set(not_tracked))),
        actual_savings_ytd=worth.savings_ytd(as_of) if worth.available else None,
        net_worth=worth.net_worth(as_of) if worth.available else None,
        loan_outstanding_now=worth.loan_outstanding(as_of) if worth.available else None,
        loan_outstanding_6m=worth.loan_outstanding(calendar.add_months(as_of, 6))
        if worth.available
        else None,
    )
