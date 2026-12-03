"""The balance sheet (research R4).

Assets and liabilities at a date are ledger balances at rupee value, grouped by report class and
cut by view and scope with the share versions in force on that date. Investments and gold show at
market value with cost alongside (basis `market`) or at cost. Unknown values are listed in a note and
mark the report incomplete; they are never counted as zero.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal

from pfm.reporting.domain import checks, currency
from pfm.reporting.domain import columns as cols
from pfm.reporting.domain.classes import (
    ASSET_CLASSES,
    LABELS,
    LIABILITY_CLASSES,
    MARKET_CLASSES,
    ReportClass,
)
from pfm.reporting.domain.model import (
    Basis,
    DrillDescriptor,
    Line,
    Note,
    ReportParams,
    Scope,
    Section,
    Statement,
    Status,
)
from pfm.reporting.domain.ports import AccountInfo, Facts, Valuation
from pfm.reporting.domain.views import Signature, scoped_total, weights

ZERO = Decimal(0)


@dataclass
class Item:
    account: AccountInfo
    value: Decimal | None  # amount owned or owed, in rupees, in scope
    cost: Decimal | None = None
    status: Status = Status.DERIVED
    held_by_other: bool = False
    valuation_date: dt.date | None = None


@dataclass
class Position:
    """Every balance-sheet figure at one date; the movement and the positions interface reuse it."""

    as_at: dt.date
    items: list[Item] = field(default_factory=list)
    notes: list[Note] = field(default_factory=list)
    valuation_dates: dict[str, str] = field(default_factory=dict)
    incomplete: bool = False
    market_gap: Decimal = ZERO  # market - book over investments and gold (known values only)

    def total(self, classes: tuple[ReportClass, ...]) -> Decimal:
        return sum(
            (
                i.value
                for i in self.items
                if i.account.report_class in classes and i.value is not None
            ),
            ZERO,
        )

    @property
    def assets(self) -> Decimal:
        return self.total(ASSET_CLASSES)

    @property
    def liabilities(self) -> Decimal:
        return self.total(LIABILITY_CLASSES)

    @property
    def net_worth(self) -> Decimal:
        return self.assets - self.liabilities


def _is_stale(valuation: Valuation, as_at: dt.date) -> bool:
    if valuation.stale or valuation.valuation_date is None:
        return True
    return (as_at - valuation.valuation_date).days > valuation.stale_after_days


def _share(
    facts: Facts, account: AccountInfo, as_at: dt.date, params: ReportParams, value: Decimal
) -> tuple[Decimal, bool, bool]:
    """(value in scope, attributable, held in someone else's name)."""
    fractions = facts.shares.fractions(account.id, as_at)
    held = any(f.legal_pct != f.responsibility_pct for f in fractions)
    if params.scope.kind == "household":
        return value, True, held
    signature: Signature = weights(fractions, params.view)
    scoped, ok = scoped_total(value, signature, params.scope)
    return scoped, ok, held


def position(facts: Facts, params: ReportParams, as_at: dt.date) -> Position:
    pos = Position(as_at)
    balances = facts.ledger.net_debits(as_at)
    market = facts.valuations.market_values(as_at) if params.basis is Basis.MARKET else None
    market_checked = params.basis is Basis.MARKET
    port_gap = False
    unknown: list[str] = []
    stale: list[str] = []
    unattributed = False
    for account in facts.accounts.accounts().values():
        if (
            account.report_class not in ASSET_CLASSES
            and account.report_class not in LIABILITY_CLASSES
        ):
            continue
        net = balances.get(account.id, ZERO)
        if net == 0 and account.first_activity is None:
            continue
        natural = net if account.ledger_type == "asset" else -net
        value, rate_date = currency.to_inr(natural, account.currency, as_at, facts.fx)
        item = Item(account, value, status=Status.DERIVED)
        note = currency.rate_note(account, rate_date, as_at)
        if note:
            pos.notes.append(note)
        if value is None:
            item.status = Status.UNKNOWN
            unknown.append(account.name)
        elif account.report_class in MARKET_CLASSES and market_checked:
            item.cost = value
            if market is None:
                port_gap = True
                item.status = Status.INFERRED
            else:
                found = market.get(account.id)
                if found is None or found.market_value is None:
                    item.value, item.status = None, Status.UNKNOWN
                    unknown.append(account.name)
                else:
                    item.value, item.status = found.market_value, Status.VERIFIED
                    item.valuation_date = found.valuation_date
                    pos.valuation_dates[str(account.id)] = (
                        found.published_at.isoformat()
                        if found.published_at
                        else (found.valuation_date.isoformat() if found.valuation_date else "")
                    )
                    if _is_stale(found, as_at):
                        stale.append(account.name)
                        item.status = Status.INFERRED
        if item.value is not None:
            scoped, ok, held = _share(facts, account, as_at, params, item.value)
            item.held_by_other = held
            if item.cost is not None:
                item.cost = _share(facts, account, as_at, params, item.cost)[0]
            unattributed = unattributed or not ok
            item.value = scoped
            if item.cost is not None and market is not None:
                pos.market_gap += scoped - item.cost
        if (item.value is not None and (item.value != 0 or item.cost)) or item.value is None:
            pos.items.append(item)
    if port_gap:
        pos.notes.append(
            Note(
                "port_unavailable",
                "info",
                "Market values aren't available yet, so investments and gold are shown at cost.",
            )
        )
    if unknown:
        pos.notes.append(
            Note(
                "unknown_values",
                "warning",
                "No value is known for: " + ", ".join(sorted(unknown)) + ".",
            )
        )
    if stale:
        pos.notes.append(
            Note(
                "stale_price",
                "warning",
                "These prices are out of date: " + ", ".join(sorted(stale)) + ".",
            )
        )
    unclassified = [i.account.name for i in pos.items if not i.account.classified]
    if unclassified:
        pos.notes.append(
            Note(
                "unclassified",
                "warning",
                "These accounts have no type yet and are shown as other: "
                + ", ".join(sorted(unclassified))
                + ".",
            )
        )
    if unattributed:
        pos.notes.append(
            Note(
                "unattributed",
                "warning",
                "Some accounts have no recorded holders and are left out of this member's figures.",
            )
        )
    pos.incomplete = bool(unknown or stale)
    return pos


def build(params: ReportParams, facts: Facts) -> Statement:
    columns = [c for c in cols.build_columns(params) if c.key != "total"]
    positions = [position(facts, params, c.end) for c in columns]
    notes: list[Note] = list(positions[0].notes)
    seen = {n.text for n in notes}
    for pos in positions[1:]:
        notes.extend(n for n in pos.notes if n.text not in seen)
    by_class: dict[ReportClass, dict[uuid.UUID, list[Item | None]]] = defaultdict(dict)
    for i, pos in enumerate(positions):
        for item in pos.items:
            row = by_class[item.account.report_class].setdefault(
                item.account.id, [None] * len(positions)
            )
            row[i] = item
    sections: list[Section] = []
    for group, classes in (("assets", ASSET_CLASSES), ("liabilities", LIABILITY_CLASSES)):
        for report_class in classes:
            rows = by_class.get(report_class)
            if not rows:
                continue
            lines = []
            for account_id, items in sorted(rows.items(), key=lambda kv: _name(kv[1])):
                first = next(i for i in items if i is not None)
                values = tuple(i.value if i is not None else ZERO for i in items)
                lines.append(
                    Line(
                        key=f"acct:{account_id}",
                        label=first.account.name,
                        level=1,
                        values=values,
                        status=first.status,
                        held_by_other=any(i.held_by_other for i in items if i),
                        change=cols.change(params.comparison, values),
                        drill=DrillDescriptor(
                            kind="accounts",
                            account_ids=(account_id,),
                            as_of=params.period.end,
                            view=params.view.value,
                            scope=params.scope,
                        ),
                        note=_cost_note(items),
                    )
                )
            subtotal = tuple(
                sum(
                    (
                        i.value
                        for i in (row[idx] for row in rows.values())
                        if i is not None and i.value is not None
                    ),
                    ZERO,
                )
                for idx in range(len(positions))
            )
            sections.append(
                Section(f"{group}:{report_class.value}", LABELS[report_class], lines, subtotal)
            )
    assets = tuple(p.assets for p in positions)
    liabilities = tuple(p.liabilities for p in positions)
    net = tuple(p.net_worth for p in positions)
    statement = Statement(
        kind="balance_sheet",
        title="Balance sheet",
        columns=columns,
        sections=sections,
        totals={"assets": assets, "liabilities": liabilities, "net_worth": net},
        notes=notes,
    )
    for pos in positions:
        statement.checks.append(
            checks.run("net_worth_equation", pos.assets, pos.liabilities, pos.net_worth)
        )
    return statement


def _name(items: list[Item | None]) -> str:
    return next(i for i in items if i is not None).account.name.lower()


def _cost_note(items: list[Item | None]) -> str | None:
    first = items[0]
    if first is None or first.cost is None or first.cost == first.value:
        return None
    return f"At cost: {first.cost:.2f}"


_ = Scope
