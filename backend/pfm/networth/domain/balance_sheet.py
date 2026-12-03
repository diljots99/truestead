"""Balance sheet aggregation: the kind-to-line table and two-level lines (US1, FR-003/FR-004)."""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal

from pfm.common.networth_contract import Kind, Side, ValuedItem
from pfm.networth.domain.status_split import StatusSplit, status_split
from pfm.networth.domain.unknowns import excludes

# kind -> (group key, group label, type key, type label), in display order within a side
_G = {
    "bank": ("bank_and_cash", "Bank and cash"),
    "deposits": ("deposits", "Deposits"),
    "investments": ("investments", "Investments"),
    "retirement": ("retirement", "Retirement schemes"),
    "gold": ("gold_silver", "Gold and silver"),
    "owed_to_me": ("owed_to_me", "Money owed to me"),
    "other_assets": ("other_assets", "Other assets"),
    "loans": ("loans", "Loans"),
    "cards": ("cards", "Cards"),
    "owed": ("money_i_owe", "Money I owe"),
}


def _row(group: str, kind: Kind, label: str) -> tuple[str, str, str, str]:
    return (_G[group][0], _G[group][1], kind.value, label)


LINE_OF_KIND: dict[Kind, tuple[str, str, str, str]] = {
    Kind.BANK_ACCOUNT: _row("bank", Kind.BANK_ACCOUNT, "Bank accounts"),
    Kind.CASH: _row("bank", Kind.CASH, "Cash"),
    Kind.WALLET: _row("bank", Kind.WALLET, "Wallets"),
    Kind.FIXED_DEPOSIT: _row("deposits", Kind.FIXED_DEPOSIT, "Fixed deposits"),
    Kind.RECURRING_DEPOSIT: _row("deposits", Kind.RECURRING_DEPOSIT, "Recurring deposits"),
    Kind.LIQUID_FUND: _row("investments", Kind.LIQUID_FUND, "Liquid funds"),
    Kind.MUTUAL_FUND: _row("investments", Kind.MUTUAL_FUND, "Mutual funds"),
    Kind.STOCK: _row("investments", Kind.STOCK, "Stocks"),
    Kind.ETF: _row("investments", Kind.ETF, "ETFs"),
    Kind.CRYPTO: _row("investments", Kind.CRYPTO, "Crypto"),
    Kind.FOREIGN_HOLDING: _row("investments", Kind.FOREIGN_HOLDING, "Foreign holdings"),
    Kind.P2P_LENDING: _row("investments", Kind.P2P_LENDING, "Peer-to-peer lending"),
    Kind.EPF: _row("retirement", Kind.EPF, "EPF"),
    Kind.PPF: _row("retirement", Kind.PPF, "PPF"),
    Kind.NPS: _row("retirement", Kind.NPS, "NPS"),
    Kind.SGB: _row("gold", Kind.SGB, "Sovereign gold bonds"),
    Kind.GOLD_PHYSICAL: _row("gold", Kind.GOLD_PHYSICAL, "Physical gold"),
    Kind.GOLD_DIGITAL: _row("gold", Kind.GOLD_DIGITAL, "Digital gold"),
    Kind.SILVER: _row("gold", Kind.SILVER, "Silver"),
    Kind.RECEIVABLE_PERSON: _row("owed_to_me", Kind.RECEIVABLE_PERSON, "Owed by people"),
    Kind.RECEIVABLE_COMPANY: _row("owed_to_me", Kind.RECEIVABLE_COMPANY, "Owed by companies"),
    Kind.CARD_CREDIT_BALANCE: _row("owed_to_me", Kind.CARD_CREDIT_BALANCE, "Card credit balances"),
    Kind.VEHICLE: _row("other_assets", Kind.VEHICLE, "Vehicles"),
    Kind.PROPERTY: _row("other_assets", Kind.PROPERTY, "Property"),
    Kind.OTHER_ASSET: _row("other_assets", Kind.OTHER_ASSET, "Other assets"),
    Kind.HOME_LOAN: _row("loans", Kind.HOME_LOAN, "Home loans"),
    Kind.VEHICLE_LOAN: _row("loans", Kind.VEHICLE_LOAN, "Vehicle loans"),
    Kind.PERSONAL_LOAN: _row("loans", Kind.PERSONAL_LOAN, "Personal loans"),
    Kind.GOLD_LOAN: _row("loans", Kind.GOLD_LOAN, "Gold loans"),
    Kind.CREDIT_LINE: _row("loans", Kind.CREDIT_LINE, "Credit lines"),
    Kind.CARD_BILLED: _row("cards", Kind.CARD_BILLED, "Billed card amounts"),
    Kind.CARD_UNBILLED: _row("cards", Kind.CARD_UNBILLED, "Unbilled card spending"),
    Kind.CARD_EMI_PRINCIPAL: _row("cards", Kind.CARD_EMI_PRINCIPAL, "Card EMI principal"),
    Kind.PRIVATE_LOAN_TAKEN: _row("owed", Kind.PRIVATE_LOAN_TAKEN, "Borrowed from people"),
    Kind.OTHER_PAYABLE: _row("owed", Kind.OTHER_PAYABLE, "Other amounts I owe"),
}
KINDS_BY_ORDER = list(LINE_OF_KIND)


@dataclass(frozen=True)
class Line:
    key: str
    side: Side
    label: str
    amount: Decimal
    cost: Decimal | None
    item_count: int
    unknown_count: int
    status_split: StatusSplit
    oldest_valuation: dt.date | None
    newest_valuation: dt.date | None
    children: tuple[Line, ...] = ()
    kinds: tuple[Kind, ...] = ()


@dataclass(frozen=True)
class BalanceSheet:
    assets_total: Decimal
    liabilities_total: Decimal
    net_worth: Decimal
    excludes_assets: int
    excludes_liabilities: int
    lines: list[Line] = field(default_factory=list)
    status_split_assets: StatusSplit = field(default_factory=StatusSplit)
    status_split_liabilities: StatusSplit = field(default_factory=StatusSplit)

    @property
    def complete(self) -> bool:
        return self.excludes_assets == 0 and self.excludes_liabilities == 0


def line_key(side: Side, group: str, kind: str | None = None) -> str:
    base = f"{'assets' if side is Side.ASSET else 'liabilities'}.{group}"
    return f"{base}.{kind}" if kind else base


def _line(
    key: str,
    side: Side,
    label: str,
    items: Sequence[ValuedItem],
    basis: str,
    person: uuid.UUID | None,
    children: tuple[Line, ...],
    kinds: tuple[Kind, ...],
) -> Line:
    known = [(i, i.amount_for(basis, person)) for i in items]
    costs = [i.cost_inr for i in items if i.cost_inr is not None and not i.is_unknown]
    dates = [i.valuation_date for i in items if i.valuation_date and not i.is_unknown]
    return Line(
        key=key,
        side=side,
        label=label,
        amount=sum((a for _, a in known if a is not None), Decimal(0)),
        cost=sum(costs, Decimal(0)) if costs else None,
        item_count=len(items),
        unknown_count=sum(1 for _, a in known if a is None),
        status_split=status_split(items, basis, person),
        oldest_valuation=min(dates, default=None),
        newest_valuation=max(dates, default=None),
        children=children,
        kinds=kinds,
    )


def build(items: Sequence[ValuedItem], basis: str, person: uuid.UUID | None) -> BalanceSheet:
    """Totals and two-level lines for a scope. Unknown items are counted, never summed."""
    scoped = [i for i in items if i.involves(person)]
    by_kind: dict[Kind, list[ValuedItem]] = {}
    for item in scoped:
        by_kind.setdefault(item.kind, []).append(item)
    lines: list[Line] = []
    for side in (Side.ASSET, Side.LIABILITY):
        groups: dict[str, list[Kind]] = {}
        for kind in KINDS_BY_ORDER:
            if kind in by_kind and (kind in by_kind) and by_kind[kind][0].side is side:
                groups.setdefault(LINE_OF_KIND[kind][0], []).append(kind)
        for group, kinds in groups.items():
            kids = tuple(
                _line(
                    line_key(side, group, k.value),
                    side,
                    LINE_OF_KIND[k][3],
                    by_kind[k],
                    basis,
                    person,
                    (),
                    (k,),
                )
                for k in kinds
            )
            all_items = [i for k in kinds for i in by_kind[k]]
            lines.append(
                _line(
                    line_key(side, group),
                    side,
                    LINE_OF_KIND[kinds[0]][1],
                    all_items,
                    basis,
                    person,
                    kids,
                    tuple(kinds),
                )
            )
    side_items = {s: [i for i in scoped if i.side is s] for s in Side}
    assets = sum((ln.amount for ln in lines if ln.side is Side.ASSET), Decimal(0))
    liabilities = sum((ln.amount for ln in lines if ln.side is Side.LIABILITY), Decimal(0))
    return BalanceSheet(
        assets_total=assets,
        liabilities_total=liabilities,
        net_worth=assets - liabilities,
        excludes_assets=excludes(scoped, Side.ASSET),
        excludes_liabilities=excludes(scoped, Side.LIABILITY),
        lines=lines,
        status_split_assets=status_split(side_items[Side.ASSET], basis, person),
        status_split_liabilities=status_split(side_items[Side.LIABILITY], basis, person),
    )


def find_line(sheet: BalanceSheet, key: str) -> Line | None:
    for line in sheet.lines:
        if line.key == key:
            return line
        for child in line.children:
            if child.key == key:
                return child
    return None


def items_of_line(
    items: Sequence[ValuedItem], line: Line, person: uuid.UUID | None
) -> list[ValuedItem]:
    wanted = set(line.kinds)
    return [i for i in items if i.kind in wanted and i.involves(person)]
