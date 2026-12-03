"""The annual pack: every statement and schedule for one period, built from one fact set (T085)."""

from __future__ import annotations

from dataclasses import replace

from pfm.reporting.application import generate as gen
from pfm.reporting.domain import (
    balance_sheet,
    cash_flow,
    income_expense,
    net_worth_movement,
    schedules,
    trial_balance,
)
from pfm.reporting.domain.model import (
    Comparison,
    Note,
    ReportParams,
    ReportType,
    ScheduleKind,
    Statement,
)
from pfm.reporting.domain.periods import months_in
from pfm.reporting.domain.ports import Facts


def assemble(params: ReportParams, facts: Facts) -> gen.Generated:
    def variant(kind: ReportType, **changes: object) -> ReportParams:
        fields: dict[str, object] = {"comparison": Comparison.NONE, **changes}
        return replace(params, type=kind, schedule_kind=None, **fields)  # type: ignore[arg-type]

    monthly = 2 <= len(months_in(params.period)) <= 13
    statements: list[Statement] = [
        income_expense.build(
            variant(
                ReportType.INCOME_EXPENSE,
                **({"comparison": Comparison.MONTHLY} if monthly else {}),
            ),
            facts,
        )
    ]
    bs_params = variant(ReportType.BALANCE_SHEET)
    statements.append(balance_sheet.build(bs_params, facts))
    statements.append(net_worth_movement.build(bs_params, facts))
    if params.scope.kind == "household":
        statements.append(cash_flow.build(variant(ReportType.CASH_FLOW), facts))
    else:
        skipped = Statement("cash_flow", "Cash flow statement", [], [], {})
        skipped.notes.append(
            Note(
                "not_for_member",
                "info",
                "The cash flow statement is only available for the whole household.",
            )
        )
        statements.append(skipped)
    statements.append(trial_balance.build(variant(ReportType.TRIAL_BALANCE), facts))
    for kind in ScheduleKind:
        statements.append(
            schedules.build(
                replace(
                    params, type=ReportType.SCHEDULE, schedule_kind=kind, comparison=Comparison.NONE
                ),
                facts,
            )
        )
    return gen.finish(params, facts, statements)
