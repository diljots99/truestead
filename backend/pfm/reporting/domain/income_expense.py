"""The income and expense statement (research R3).

Transfers, card bill payments, loan principal and asset purchases post to balance-sheet accounts,
so they never reach this builder: it reads income and expense postings only (property-tested).
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections import defaultdict
from collections.abc import Sequence
from decimal import Decimal

from pfm.reporting.domain import columns as cols
from pfm.reporting.domain.model import (
    Column,
    Comparison,
    DrillDescriptor,
    Line,
    Note,
    ReportParams,
    Scope,
    Section,
    Statement,
    Status,
)
from pfm.reporting.domain.ports import AccountInfo, CategoryNode, Facts, FlowRow
from pfm.reporting.domain.views import Signature, scoped_total, weights

ZERO = Decimal(0)


def _cell_sums(
    rows: Sequence[FlowRow],
    columns: Sequence[Column],
    params: ReportParams,
    facts: Facts,
) -> tuple[dict[tuple[uuid.UUID, int], Decimal], dict[uuid.UUID, set[str]], bool]:
    """Amount per (category, column) in scope, the entries behind each category, unattributed flag."""
    groups: dict[tuple[uuid.UUID, int, Signature | None], Decimal] = defaultdict(lambda: ZERO)
    entries: dict[uuid.UUID, set[str]] = defaultdict(set)
    member = params.scope.kind == "member"
    share_cache: dict[tuple[uuid.UUID, dt.date], Signature | None] = {}
    for row in rows:
        idx = cols.column_index(columns, row.on)
        if not idx:
            continue
        signature: Signature | None = None
        if member:
            key = (row.carrier_account_id or uuid.UUID(int=0), row.on)
            if key not in share_cache:
                share_cache[key] = (
                    weights(facts.shares.fractions(key[0], row.on), params.view)
                    if row.carrier_account_id
                    else None
                )
            signature = share_cache[key]
        for i in idx:
            groups[(row.category_id, i, signature)] += row.amount
        entries[row.category_id].add(str(row.entry_id))
    sums: dict[tuple[uuid.UUID, int], Decimal] = defaultdict(lambda: ZERO)
    unattributed = False
    for (category_id, i, signature), total in groups.items():
        value, ok = scoped_total(total, signature, params.scope)
        unattributed = unattributed or not ok
        sums[(category_id, i)] += value
    return sums, entries, unattributed


def _tree_lines(
    nodes: Sequence[CategoryNode],
    kind: str,
    sums: dict[tuple[uuid.UUID, int], Decimal],
    ncols: int,
    drill_for: dict[uuid.UUID, DrillDescriptor],
) -> tuple[list[Line], list[Decimal]]:
    children: dict[uuid.UUID | None, list[CategoryNode]] = defaultdict(list)
    ids = {n.id for n in nodes}
    for node in sorted(nodes, key=lambda n: n.name.lower()):
        if node.kind != kind:
            continue
        parent = node.parent_id if node.parent_id in ids else None
        children[parent].append(node)

    def visit(node: CategoryNode, level: int) -> tuple[list[Line], list[Decimal]]:
        own = [sums.get((node.id, i), ZERO) for i in range(ncols)]
        child_lines: list[Line] = []
        total = list(own)
        for child in children.get(node.id, []):
            lines, child_total = visit(child, level + 1)
            child_lines.extend(lines)
            total = [a + b for a, b in zip(total, child_total, strict=True)]
        if not any(total) and not any(own):
            return [], total
        line = Line(
            key=f"cat:{node.id}",
            label=node.name,
            level=level,
            values=tuple(total),
            status=Status.DERIVED,
            drill=drill_for.get(node.id),
        )
        return [line, *child_lines], total

    lines: list[Line] = []
    grand = [ZERO] * ncols
    for top in children.get(None, []):
        sub, total = visit(top, 0)
        lines.extend(sub)
        grand = [a + b for a, b in zip(grand, total, strict=True)]
    return lines, grand


def build(params: ReportParams, facts: Facts) -> Statement:
    columns = cols.build_columns(params)
    start, end = cols.overall_range(columns)
    months = _months(start, end)
    cutoff = facts.ledger.tag_cutoff(months) or facts.now
    nodes = list(facts.ledger.category_tree(cutoff))
    rows = list(facts.ledger.flows(start, end, cutoff))
    sums, entries, unattributed = _cell_sums(rows, columns, params, facts)
    ncols = len(columns)
    notes: list[Note] = []

    drill_for = {
        n.id: DrillDescriptor(
            kind="entries",
            category_ids=(n.id,),
            tag_cutoff=cutoff,
            start=params.period.start,
            end=params.period.end,
            view=params.view.value,
            scope=params.scope,
        )
        for n in nodes
    }
    income_lines, income_total = _tree_lines(nodes, "income", sums, ncols, drill_for)
    expense_lines, expense_total = _tree_lines(nodes, "expense", sums, ncols, drill_for)

    # realised investment gains: a distinct income line fed by the investments port
    gains = facts.gains.total(params.period.start, params.period.end)
    if gains is None:
        notes.append(
            Note(
                "port_unavailable",
                "info",
                "Realised investment gains aren't available yet.",
                ("gains",),
            )
        )
    elif gains != 0:
        values = [ZERO] * ncols
        for i, col in enumerate(columns):
            if col.key == "total":
                continue
            assert col.start is not None
            g = facts.gains.total(col.start, col.end)
            values[i] = g if g is not None else ZERO
        cols.with_total(columns, values)
        income_lines.append(
            Line("gains", "Realised investment gains", 0, tuple(values), Status.DERIVED)
        )
        income_total = [a + b for a, b in zip(income_total, values, strict=True)]

    eps_line: Line | None = None
    if facts.retirement is not None:
        flows = facts.retirement.flows(params.period.start, params.period.end)
        if flows is not None:
            if flows.employer_contribution:
                vals = [ZERO] * ncols
                vals[0] = flows.employer_contribution
                income_lines.append(
                    Line(
                        "retirement_employer", "Employer EPF and NPS contributions", 0, tuple(vals)
                    )
                )
                income_total = [a + b for a, b in zip(income_total, vals, strict=True)]
            if flows.eps:
                vals = [ZERO] * ncols
                vals[0] = flows.eps
                eps_line = Line(
                    "retirement_eps", "EPS pension (not counted in net savings)", 0, tuple(vals)
                )

    uncategorised = [n for n in nodes if n.is_uncategorised]
    for node in uncategorised:
        amount = sum((sums.get((node.id, i), ZERO) for i in range(ncols)), ZERO)
        if amount:
            notes.append(
                Note(
                    "uncategorised",
                    "warning",
                    f"{node.name} has amounts that need a category. Review them before relying on this report.",
                    (f"cat:{node.id}",),
                )
            )
    if unattributed:
        notes.append(
            Note(
                "unattributed",
                "warning",
                "Some amounts sit on accounts with no recorded holders, so they are not in this member's figures.",
            )
        )
    notes.extend(_started_mid_period(facts, params))
    if not income_lines and not expense_lines:
        notes.append(Note("no_activity", "info", "Nothing was recorded for this period and scope."))
    if params.period.is_to_date(facts.today):
        notes.append(Note("to_date", "info", "This period hasn't finished. Figures are to date."))

    cols.with_total(columns, income_total)
    cols.with_total(columns, expense_total)
    net = [a - b for a, b in zip(income_total, expense_total, strict=True)]
    for line in [*income_lines, *expense_lines]:
        line.values = tuple(cols.with_total(columns, list(line.values)))  # type: ignore[arg-type]
        line.change = cols.change(params.comparison, line.values)
    sections = [
        Section("income", "Income", income_lines, tuple(income_total)),
        Section("expenses", "Expenses", expense_lines, tuple(expense_total)),
    ]
    if eps_line:
        sections.append(
            Section("not_in_net_savings", "Not counted in net savings", [eps_line], eps_line.values)
        )
    statement = Statement(
        kind="income_expense",
        title="Income and expense statement",
        columns=columns,
        sections=sections,
        totals={
            "income": tuple(income_total),
            "expenses": tuple(expense_total),
            "net_savings": tuple(net),
        },
        notes=notes,
        source_index={f"cat:{k}": sorted(v) for k, v in entries.items()},
    )
    if params.comparison is Comparison.MONTHLY:
        from pfm.reporting.domain import checks

        monthly = sum(net[:-1], ZERO)
        statement.checks.append(checks.run("monthly_sums", monthly, net[-1]))
    return statement


def _months(start: dt.date, end: dt.date) -> list[str]:
    from pfm.reporting.domain.periods import Period, PeriodKind, month_keys

    return month_keys(Period(PeriodKind.CUSTOM, start, end))


def _started_mid_period(facts: Facts, params: ReportParams) -> list[Note]:
    notes = []
    for account in facts.accounts.accounts().values():
        first = account.first_activity
        if (
            first is not None
            and params.period.start < first <= params.period.end
            and _held(account)
        ):
            notes.append(
                Note(
                    "started_mid_period",
                    "info",
                    f"{account.name} was first tracked on {first.isoformat()}, so its figures start there.",
                    (f"account:{account.id}",),
                )
            )
    return notes


def _held(account: AccountInfo) -> bool:
    return account.ledger_type in ("asset", "liability")


_ = Scope  # re-exported for callers building scoped params
