"""Per-property P&L, NOI and yield (US8: T140). Computed on read from ledger lines tagged with the
property; nothing is stored.

OQ-14 (interim default): a co-owner's pending entries are never in these figures. The rule lives
in `include_pending` so the final decision can change without a data migration.
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from decimal import Decimal

from pfm.common.money import Money
from pfm.properties.application import ports, properties
from pfm.properties.domain import pnl as rules
from pfm.properties.domain import shares as share_rules
from pfm.properties.infrastructure import models as m

ZERO = Decimal("0.00")


def include_pending() -> bool:
    """OQ-14 interim rule: pending (Inferred) co-owner entries are not in the P&L."""
    return False


@dataclass(frozen=True)
class PnlResult:
    pnl: rules.Pnl
    valuation_source: str | None
    valuation_as_of: dt.date | None
    by_person: dict[uuid.UUID, rules.Pnl]
    line_ids: list[uuid.UUID]


def financial_year(on: dt.date) -> tuple[dt.date, dt.date]:
    """The Indian financial year (April to March) containing `on`."""
    start_year = on.year if on.month >= 4 else on.year - 1
    return dt.date(start_year, 4, 1), dt.date(start_year + 1, 3, 31)


def _vacancy(prop: m.ManagedProperty, start: dt.date, end: dt.date) -> Decimal | None:
    total = ZERO
    for unit in m.Unit.objects.filter(property=prop, status="active"):
        days = (end - start).days + 1
        occupied = 0
        last_rent: Decimal | None = None
        for t in m.Tenancy.objects.filter(unit=unit).exclude(status="upcoming"):
            lo = max(start, t.start_date)
            hi = min(end, t.moved_out_on or t.end_date or end)
            if hi >= lo:
                occupied += (hi - lo).days + 1
            term = m.TenancyTerm.objects.filter(tenancy=t).order_by("-effective_from").first()
            last_rent = term.base_rent if term else last_rent
        vacant = max(days - occupied, 0)
        if vacant == 0:
            continue
        loss = rules.vacancy_loss(vacant, unit.asking_rent, last_rent, 30)
        if loss is None:
            return None  # unknown stays unknown, never zero
        total += loss
    return total


def compute(
    prop: m.ManagedProperty, start: dt.date, end: dt.date, view: str = "total"
) -> PnlResult:
    lines = ports.reporting().property_lines(prop.id, start, end)
    income = sum((x.amount for x in lines if x.kind == "income"), ZERO)
    expenses: dict[str, Decimal] = {}
    recoveries: dict[str, Decimal] = {}
    for x in lines:
        if x.kind == "expense":
            expenses[x.category] = expenses.get(x.category, ZERO) + x.amount
        elif x.kind == "recovery":
            recoveries[x.category] = recoveries.get(x.category, ZERO) + x.amount
    val = ports.reporting().valuation(prop.asset_id, end)
    interest = ports.reporting().loan_interest(prop.id, start, end)
    whole = rules.compute_pnl(
        income, expenses, recoveries, val.value, val.cost, interest, _vacancy(prop, start, end)
    )
    by_person: dict[uuid.UUID, rules.Pnl] = {}
    if view == "share":
        inc_shares, _ = properties.shares_in_force(prop, "income", end)
        exp_shares, _ = properties.shares_in_force(prop, "expense", end)
        inc = share_rules.split(Money(income, "INR"), inc_shares) if inc_shares else {}
        for person, part in inc.items():
            exp = (
                share_rules.split(Money(whole.total_expenses, "INR"), exp_shares)
                if exp_shares
                else {}
            )
            e = exp.get(person, Money(ZERO, "INR")).amount
            by_person[person] = rules.compute_pnl(
                part.amount, {"all": e}, {}, None, None, ZERO, None
            )
    return PnlResult(whole, val.source, val.as_of, by_person, [x.entry_id for x in lines])
