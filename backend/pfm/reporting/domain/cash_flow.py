"""The cash flow statement (research R5, decision Q10).

Direct, by leg: for every entry that touches a cash or card account, each non-cash leg adds
-(debit - credit) to a section chosen by that leg's class. Legs between two cash accounts cancel.
Because each entry balances, the sections add up to the change in cash exactly; the independent
change in cash-class balances is then compared, and a failure is shown, never hidden.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections import defaultdict
from decimal import Decimal

from pfm.reporting.domain import checks
from pfm.reporting.domain import columns as cols
from pfm.reporting.domain.classes import LABELS, ReportClass
from pfm.reporting.domain.model import (
    Column,
    Line,
    Note,
    ParamsError,
    ReportParams,
    Section,
    Statement,
)
from pfm.reporting.domain.ports import Facts, LegRow

ZERO = Decimal(0)
SECTION_OF = {
    ReportClass.INCOME: "day_to_day",
    ReportClass.EXPENSE: "day_to_day",
    ReportClass.INVESTMENT: "investing",
    ReportClass.GOLD: "investing",
    ReportClass.DEPOSIT: "investing",
    ReportClass.OTHER_ASSET: "investing",
    ReportClass.RECEIVABLE: "investing",
    ReportClass.LOAN: "borrowing",
    ReportClass.CARD: "borrowing",
    ReportClass.PAYABLE: "borrowing",
    ReportClass.OTHER_LIABILITY: "borrowing",
    ReportClass.EQUITY: "opening",
}
SECTION_LABELS = {
    "day_to_day": "Day-to-day income and spending",
    "investing": "Investing and saving",
    "borrowing": "Borrowing and repayments",
    "opening": "Opening balances and adjustments",
}
SECTION_ORDER = ["day_to_day", "investing", "borrowing", "opening"]


def build(params: ReportParams, facts: Facts) -> Statement:
    if params.scope.kind != "household":
        raise ParamsError("The cash flow statement is only available for the whole household.")
    columns = cols.build_columns(params)
    start, end = cols.overall_range(columns)
    accounts = facts.accounts.accounts()
    cash_ids = {a.id for a in accounts.values() if a.report_class is ReportClass.CASH}
    card_ids = {a.id for a in accounts.values() if a.report_class is ReportClass.CARD}
    legs = facts.ledger.legs(start, end, cash_ids | card_ids)
    by_entry: dict[uuid.UUID, list[LegRow]] = defaultdict(list)
    for leg in legs:
        by_entry[leg.entry_id].append(leg)
    ncols = len(columns)
    cells: dict[tuple[str, ReportClass], list[Decimal]] = defaultdict(lambda: [ZERO] * ncols)
    entries: dict[str, set[str]] = defaultdict(set)
    notes: list[Note] = []
    unclassified = False
    for entry_id, entry_legs in by_entry.items():
        idx = cols.column_index(columns, entry_legs[0].on)
        for leg in entry_legs:
            info = accounts.get(leg.ledger_account_id)
            if info is None:
                unclassified = True
                continue
            if info.report_class is ReportClass.CASH:
                continue
            section = SECTION_OF[info.report_class]
            for i in idx:
                cells[(section, info.report_class)][i] += -leg.net_debit
            entries[f"{section}:{info.report_class.value}"].add(str(entry_id))
    if unclassified:
        notes.append(
            Note("unclassified", "warning", "Some postings are on accounts that aren't classified.")
        )
    sections: list[Section] = []
    grand = [ZERO] * ncols
    for section in SECTION_ORDER:
        lines = []
        sub = [ZERO] * ncols
        for (sec, report_class), values in sorted(cells.items(), key=lambda kv: kv[0][1].value):
            if sec != section or (not any(values) and f"{sec}:{report_class.value}" not in entries):
                continue
            lines.append(
                Line(
                    f"{sec}:{report_class.value}",
                    _label(sec, report_class),
                    1,
                    tuple(cols.with_total(columns, list(values))),
                )
            )
            sub = [a + b for a, b in zip(sub, values, strict=True)]
        if section == "opening" and not lines:
            continue
        cols.with_total(columns, sub)
        sections.append(Section(section, SECTION_LABELS[section], lines, tuple(sub)))
        grand = [a + (b or ZERO) for a, b in zip(grand, sub, strict=True)]
        if columns[-1].key == "total":
            grand[-1] = sum(grand[:-1], ZERO)
    statement = Statement(
        kind="cash_flow",
        title="Cash flow statement",
        columns=columns,
        sections=sections,
        totals={"change_in_cash": tuple(grand)},
        notes=notes,
        source_index={k: sorted(v) for k, v in entries.items()},
    )
    # the independent figure: change in the balances of cash-class accounts over the period
    first_day = params.period.start - dt.timedelta(days=1)
    before = facts.ledger.net_debits(first_day)
    after = facts.ledger.net_debits(params.period.end)
    change = sum((after.get(i, ZERO) - before.get(i, ZERO) for i in cash_ids), ZERO)
    statement.checks.append(
        checks.run("cash_flow_ties", grand[-1] if columns[-1].key == "total" else grand[0], change)
    )
    return statement


def _label(section: str, report_class: ReportClass) -> str:
    if section == "day_to_day":
        return "Income received" if report_class is ReportClass.INCOME else "Spending"
    if report_class is ReportClass.CARD:
        return "Spending financed by credit cards"
    return LABELS[report_class]


_ = Column
