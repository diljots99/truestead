"""Supporting schedules (US8): detail that totals to a statement line (`schedule_ties`).

Loans and cards come from their ports; until a port answers, the schedule says "not available yet"
and carries no figures, never zero.
"""

from __future__ import annotations

from decimal import Decimal

from pfm.reporting.domain import balance_sheet, checks
from pfm.reporting.domain import income_expense as ie
from pfm.reporting.domain.classes import ReportClass
from pfm.reporting.domain.model import (
    Check,
    Column,
    Line,
    Note,
    ReportParams,
    ReportType,
    ScheduleKind,
    Section,
    Statement,
    Status,
)
from pfm.reporting.domain.ports import Facts

ZERO = Decimal(0)
TITLES = {
    ScheduleKind.ACCOUNTS: "Accounts schedule",
    ScheduleKind.LOANS: "Loans schedule",
    ScheduleKind.CARDS: "Credit cards schedule",
    ScheduleKind.INVESTMENTS: "Investments schedule",
    ScheduleKind.RECEIVABLES_PAYABLES: "Receivables and payables schedule",
    ScheduleKind.CATEGORY_DETAIL: "Category detail schedule",
}


def _by_class(
    params: ReportParams, facts: Facts, classes: tuple[ReportClass, ...], name: str
) -> Statement:
    pos = balance_sheet.position(facts, params, params.period.end)
    columns = [Column("balance", "Balance", None, params.period.end)]
    sections: list[Section] = []
    checks_: list[Check] = []
    for report_class in classes:
        items = sorted(
            (i for i in pos.items if i.account.report_class is report_class),
            key=lambda i: i.account.name.lower(),
        )
        if not items:
            continue
        lines = [
            Line(f"acct:{i.account.id}", i.account.name, 1, (i.value,), i.status, i.held_by_other)
            for i in items
        ]
        total = sum((i.value for i in items if i.value is not None), ZERO)
        sections.append(
            Section(
                report_class.value, report_class.value.replace("_", " ").title(), lines, (total,)
            )
        )
        line_total = pos.total((report_class,))
        checks_.append(
            checks.run("schedule_ties", f"{name}:{report_class.value}", total, line_total)
        )
    statement = Statement(
        "schedule", TITLES[ScheduleKind(name)], columns, sections, {}, list(pos.notes)
    )
    statement.checks.extend(checks_)
    return statement


def build(params: ReportParams, facts: Facts) -> Statement:
    kind = params.schedule_kind
    assert kind is not None and params.type is ReportType.SCHEDULE
    if kind is ScheduleKind.ACCOUNTS:
        from pfm.reporting.domain.classes import ASSET_CLASSES, LIABILITY_CLASSES

        return _by_class(params, facts, (*ASSET_CLASSES, *LIABILITY_CLASSES), kind.value)
    if kind is ScheduleKind.RECEIVABLES_PAYABLES:
        return _by_class(params, facts, (ReportClass.RECEIVABLE, ReportClass.PAYABLE), kind.value)
    if kind is ScheduleKind.INVESTMENTS:
        return _by_class(
            params,
            facts,
            (ReportClass.INVESTMENT, ReportClass.GOLD, ReportClass.DEPOSIT),
            kind.value,
        )
    if kind is ScheduleKind.CATEGORY_DETAIL:
        return _category_detail(params, facts)
    return _port_schedule(params, facts, kind)


def _category_detail(params: ReportParams, facts: Facts) -> Statement:
    plain = ReportParams(
        type=ReportType.INCOME_EXPENSE, period=params.period, view=params.view, scope=params.scope
    )
    base = ie.build(plain, facts)
    sections = [Section(s.key, s.label, list(s.lines), s.subtotal) for s in base.sections]
    statement = Statement(
        "schedule",
        TITLES[ScheduleKind.CATEGORY_DETAIL],
        base.columns,
        sections,
        dict(base.totals),
        list(base.notes),
    )
    for section in sections:
        top = sum((ln.values[0] or ZERO for ln in section.lines if ln.level == 0), ZERO)
        statement.checks.append(
            checks.run("schedule_ties", f"category_detail:{section.key}", top, section.subtotal[0])
        )
    return statement


def _port_schedule(params: ReportParams, facts: Facts, kind: ScheduleKind) -> Statement:
    is_loans = kind is ScheduleKind.LOANS
    rows = (facts.loans if is_loans else facts.cards).rows(params.period.end)
    columns = [Column("outstanding", "Outstanding", None, params.period.end)]
    statement = Statement("schedule", TITLES[kind], columns, [], {})
    if rows is None:
        statement.notes.append(
            Note("port_unavailable", "info", f"The {kind.value} schedule isn't available yet.")
        )
        return statement
    lines = [
        Line(f"acct:{r.ledger_account_id}", r.name, 1, (r.outstanding,), Status.DERIVED)
        for r in rows
    ]
    total = sum((r.outstanding for r in rows), ZERO)
    statement.sections.append(Section(kind.value, TITLES[kind], lines, (total,)))
    pos = balance_sheet.position(facts, params, params.period.end)
    line = pos.total((ReportClass.LOAN if is_loans else ReportClass.CARD,))
    statement.checks.append(checks.run("schedule_ties", kind.value, total, line))
    return statement
