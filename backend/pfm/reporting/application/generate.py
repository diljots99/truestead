"""generate: params -> facts -> builders -> checks -> stamp (T031)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pfm.reporting.domain import (
    balance_sheet,
    cash_flow,
    income_expense,
    net_worth_movement,
    schedules,
    trial_balance,
)
from pfm.reporting.domain.model import (
    Check,
    Comparison,
    ReportParams,
    ReportType,
    ScheduleKind,
    Stamp,
    Statement,
)
from pfm.reporting.domain.periods import Period
from pfm.reporting.domain.ports import Facts
from pfm.reporting.domain.stamp import build_stamp


@dataclass
class Generated:
    params: ReportParams
    statements: list[Statement]
    checks: list[Check]
    stamp: Stamp
    result: dict[str, Any]
    source_index: dict[str, list[str]]

    def to_json(self) -> dict[str, Any]:
        return {
            "params": self.params.to_json(),
            "stamp": self.stamp.to_json(),
            "checks": [c.to_json() for c in self.checks],
            **self.result,
        }


def _statements(params: ReportParams, facts: Facts) -> list[Statement]:
    kind = params.type
    if kind is ReportType.INCOME_EXPENSE:
        return [income_expense.build(params, facts)]
    if kind is ReportType.BALANCE_SHEET:
        out = [balance_sheet.build(params, facts)]
        if params.comparison is not Comparison.MONTHLY:
            out.append(net_worth_movement.build(params, facts))
        return out
    if kind is ReportType.CASH_FLOW:
        return [cash_flow.build(params, facts)]
    if kind is ReportType.TRIAL_BALANCE:
        return [trial_balance.build(params, facts)]
    return [schedules.build(params, facts)]


def finish(params: ReportParams, facts: Facts, statements: list[Statement]) -> Generated:
    """Collect checks, notes and the stamp for built statements."""
    all_checks = [c for s in statements for c in s.checks]
    result = {"statements": [s.to_json() for s in statements]}
    incomplete = any(
        n.code in ("unknown_values", "stale_price") for s in statements for n in s.notes
    )
    periods: list[Period] = [params.period]
    stamp = build_stamp(
        now=facts.now,
        today=facts.today,
        periods=periods,
        locking_on=facts.ledger.locking_enabled(),
        locked=facts.ledger.locked_months(),
        incomplete=incomplete,
        valuation_dates={},
        result=result,
        checks=[c.to_json() for c in all_checks],
    )
    index: dict[str, list[str]] = {}
    for s in statements:
        index.update({f"{s.kind}/{k}": v for k, v in s.source_index.items()})
    return Generated(params, statements, all_checks, stamp, result, index)


def generate(params: ReportParams, facts: Facts) -> Generated:
    if params.type is ReportType.ANNUAL_PACK:
        from pfm.reporting.application import pack

        return pack.assemble(params, facts)
    return finish(params, facts, _statements(params, facts))


_ = ScheduleKind
