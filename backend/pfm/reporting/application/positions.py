"""`positions`: net worth and net savings, one calculation shared with the dashboard (FR-019, Q2).

F07 (net worth) calls these functions so the same figure is identical in both places. The calls go
through `PositionsPort`, so the dashboard depends on the interface, not on the statement builders.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from pfm.identity.application.membership import Actor
from pfm.reporting.domain import balance_sheet
from pfm.reporting.domain import income_expense as ie
from pfm.reporting.domain.model import Basis, ReportParams, ReportType, Scope, View
from pfm.reporting.domain.periods import Period, PeriodKind, resolve
from pfm.reporting.domain.ports import Facts
from pfm.reporting.infrastructure.facts import build_facts


@dataclass(frozen=True)
class NetWorth:
    as_at: dt.date
    assets: Decimal
    liabilities: Decimal
    net_worth: Decimal
    incomplete: bool
    notes: tuple[str, ...]


@dataclass(frozen=True)
class NetSavings:
    start: dt.date
    end: dt.date
    income: Decimal
    expenses: Decimal
    net_savings: Decimal


class PositionsPort(Protocol):
    def net_worth(
        self, as_at: dt.date, view: View = ..., scope: Scope = ..., basis: Basis = ...
    ) -> NetWorth: ...

    def net_savings(
        self, start: dt.date, end: dt.date, view: View = ..., scope: Scope = ...
    ) -> NetSavings: ...


class Positions:
    """The one implementation, over the facts ports (tests pass in-memory facts)."""

    def __init__(self, facts: Facts) -> None:
        self._facts = facts

    def net_worth(
        self,
        as_at: dt.date,
        view: View = View.RESPONSIBILITY,
        scope: Scope | None = None,
        basis: Basis = Basis.MARKET,
    ) -> NetWorth:
        params = ReportParams(
            ReportType.BALANCE_SHEET,
            Period(PeriodKind.CUSTOM, as_at, as_at),
            basis=basis,
            view=view,
            scope=scope or Scope(),
        )
        pos = balance_sheet.position(self._facts, params, as_at)
        return NetWorth(
            as_at,
            pos.assets,
            pos.liabilities,
            pos.net_worth,
            pos.incomplete,
            tuple(n.text for n in pos.notes),
        )

    def net_savings(
        self,
        start: dt.date,
        end: dt.date,
        view: View = View.RESPONSIBILITY,
        scope: Scope | None = None,
    ) -> NetSavings:
        params = ReportParams(
            ReportType.INCOME_EXPENSE,
            resolve("custom", start=start, end=end),
            view=view,
            scope=scope or Scope(),
        )
        totals = ie.build(params, self._facts).totals
        zero = Decimal(0)
        return NetSavings(
            start,
            end,
            totals["income"][0] or zero,
            totals["expenses"][0] or zero,
            totals["net_savings"][0] or zero,
        )


def for_actor(actor: Actor) -> Positions:
    return Positions(build_facts(actor))
