"""Report value objects (data-model.md ReportParams and the Result schema).

Money is `Decimal`; an unknown value is `None` with status `Unknown`, never zero. `to_json` turns a
statement into the canonical wire form (money as two-decimal strings).
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from typing import Any

from pfm.reporting.domain.formatting import money_string
from pfm.reporting.domain.periods import Period, PeriodError, PeriodKind, validate


class ParamsError(ValueError):
    """The report request isn't valid; the message is plain words."""


class ReportType(StrEnum):
    INCOME_EXPENSE = "income_expense"
    BALANCE_SHEET = "balance_sheet"
    CASH_FLOW = "cash_flow"
    TRIAL_BALANCE = "trial_balance"
    SCHEDULE = "schedule"
    ANNUAL_PACK = "annual_pack"


class ScheduleKind(StrEnum):
    ACCOUNTS = "accounts"
    LOANS = "loans"
    CARDS = "cards"
    INVESTMENTS = "investments"
    RECEIVABLES_PAYABLES = "receivables_payables"
    CATEGORY_DETAIL = "category_detail"


class Comparison(StrEnum):
    NONE = "none"
    PREVIOUS_PERIOD = "previous_period"
    SAME_PERIOD_LAST_YEAR = "same_period_last_year"
    MONTHLY = "monthly"


class Basis(StrEnum):
    MARKET = "market"
    COST = "cost"


class View(StrEnum):
    RESPONSIBILITY = "responsibility"
    LEGAL = "legal"


class Status(StrEnum):
    VERIFIED = "Verified"
    DERIVED = "Derived"
    INFERRED = "Inferred"
    UNKNOWN = "Unknown"


@dataclass(frozen=True)
class Scope:
    kind: str = "household"
    person_id: uuid.UUID | None = None

    def __post_init__(self) -> None:
        if self.kind not in ("household", "member"):
            raise ParamsError("Scope must be the household or a member.")
        if (self.kind == "member") != (self.person_id is not None):
            raise ParamsError("A member scope names the member; a household scope names no one.")

    def to_json(self) -> dict[str, Any]:
        return {"kind": self.kind, "person_id": str(self.person_id) if self.person_id else None}


@dataclass(frozen=True)
class ReportParams:
    type: ReportType
    period: Period
    schedule_kind: ScheduleKind | None = None
    comparison: Comparison = Comparison.NONE
    basis: Basis = Basis.MARKET
    view: View = View.RESPONSIBILITY
    scope: Scope = field(default_factory=Scope)
    include_zero_balances: bool = False

    def __post_init__(self) -> None:
        try:
            validate(self.period)
        except PeriodError as exc:
            raise ParamsError(str(exc)) from exc
        if (self.type is ReportType.SCHEDULE) != (self.schedule_kind is not None):
            raise ParamsError("Only a schedule report names a schedule kind, and it must.")
        if self.comparison is Comparison.MONTHLY:
            months = (
                (self.period.end.year * 12 + self.period.end.month)
                - (self.period.start.year * 12 + self.period.start.month)
                + 1
            )
            if not 2 <= months <= 13:
                raise ParamsError("A month-by-month layout needs a period of 2 to 13 months.")
        if self.include_zero_balances and self.type is not ReportType.TRIAL_BALANCE:
            raise ParamsError("Zero balances can only be included on a trial balance.")

    def to_json(self) -> dict[str, Any]:
        return {
            "type": self.type.value,
            "schedule_kind": self.schedule_kind.value if self.schedule_kind else None,
            "period": {
                "kind": self.period.kind.value,
                "start": self.period.start.isoformat(),
                "end": self.period.end.isoformat(),
            },
            "comparison": self.comparison.value,
            "basis": self.basis.value,
            "view": self.view.value,
            "scope": self.scope.to_json(),
            "include_zero_balances": self.include_zero_balances,
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> ReportParams:
        try:
            period = data["period"]
            scope = data.get("scope") or {"kind": "household"}
            person = scope.get("person_id")
            return cls(
                type=ReportType(data["type"]),
                period=Period(
                    PeriodKind(period["kind"]),
                    dt.date.fromisoformat(period["start"]),
                    dt.date.fromisoformat(period["end"]),
                ),
                schedule_kind=ScheduleKind(data["schedule_kind"])
                if data.get("schedule_kind")
                else None,
                comparison=Comparison(data.get("comparison", "none")),
                basis=Basis(data.get("basis", "market")),
                view=View(data.get("view", "responsibility")),
                scope=Scope(scope.get("kind", "household"), uuid.UUID(person) if person else None),
                include_zero_balances=bool(data.get("include_zero_balances", False)),
            )
        except (KeyError, ValueError, TypeError) as exc:
            if isinstance(exc, ParamsError):
                raise
            raise ParamsError(f"The report request isn't complete: {exc}") from exc


@dataclass(frozen=True)
class DrillDescriptor:
    kind: str  # entries | valuations | accounts
    account_ids: tuple[uuid.UUID, ...] = ()
    category_ids: tuple[uuid.UUID, ...] = ()
    tag_cutoff: dt.datetime | None = None
    start: dt.date | None = None
    end: dt.date | None = None
    as_of: dt.date | None = None
    view: str = "responsibility"
    scope: Scope = field(default_factory=Scope)

    def to_json(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "account_ids": [str(i) for i in self.account_ids],
            "category_ids": [str(i) for i in self.category_ids],
            "tag_cutoff": self.tag_cutoff.isoformat() if self.tag_cutoff else None,
            "start": self.start.isoformat() if self.start else None,
            "end": self.end.isoformat() if self.end else None,
            "as_of": self.as_of.isoformat() if self.as_of else None,
            "view": self.view,
            "scope": self.scope.to_json(),
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> DrillDescriptor:
        def day(value: str | None) -> dt.date | None:
            return dt.date.fromisoformat(value) if value else None

        scope = data.get("scope") or {"kind": "household"}
        person = scope.get("person_id")
        cutoff = data.get("tag_cutoff")
        return cls(
            kind=data["kind"],
            account_ids=tuple(uuid.UUID(i) for i in data.get("account_ids", [])),
            category_ids=tuple(uuid.UUID(i) for i in data.get("category_ids", [])),
            tag_cutoff=dt.datetime.fromisoformat(cutoff) if cutoff else None,
            start=day(data.get("start")),
            end=day(data.get("end")),
            as_of=day(data.get("as_of")),
            view=data.get("view", "responsibility"),
            scope=Scope(scope.get("kind", "household"), uuid.UUID(person) if person else None),
        )


@dataclass(frozen=True)
class Column:
    key: str
    label: str
    start: dt.date | None
    end: dt.date


@dataclass
class Line:
    key: str
    label: str
    level: int
    values: tuple[Decimal | None, ...]
    status: Status = Status.DERIVED
    held_by_other: bool = False
    change: dict[str, Any] | None = None
    drill: DrillDescriptor | None = None
    note: str | None = None


@dataclass
class Section:
    key: str
    label: str
    lines: list[Line]
    subtotal: tuple[Decimal | None, ...]


@dataclass(frozen=True)
class Note:
    code: str
    severity: str  # info | warning | error
    text: str
    line_keys: tuple[str, ...] = ()


@dataclass(frozen=True)
class Check:
    name: str
    expected: Decimal | None
    actual: Decimal | None
    ok: bool

    @property
    def difference(self) -> Decimal | None:
        if self.expected is None or self.actual is None:
            return None
        return self.actual - self.expected

    def to_json(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "expected": money_string(self.expected),
            "actual": money_string(self.actual),
            "difference": money_string(self.difference),
            "ok": self.ok,
        }


@dataclass
class Statement:
    kind: str
    title: str
    columns: list[Column]
    sections: list[Section]
    totals: dict[str, tuple[Decimal | None, ...]]
    notes: list[Note] = field(default_factory=list)
    checks: list[Check] = field(default_factory=list)
    source_index: dict[str, list[str]] = field(default_factory=dict)  # line key -> entry ids

    def to_json(self) -> dict[str, Any]:
        def vals(values: tuple[Decimal | None, ...]) -> list[str | None]:
            return [money_string(v) for v in values]

        return {
            "kind": self.kind,
            "title": self.title,
            "columns": [
                {
                    "key": c.key,
                    "label": c.label,
                    "start": c.start.isoformat() if c.start else None,
                    "end": c.end.isoformat(),
                }
                for c in self.columns
            ],
            "sections": [
                {
                    "key": s.key,
                    "label": s.label,
                    "lines": [
                        {
                            "key": ln.key,
                            "label": ln.label,
                            "level": ln.level,
                            "values": vals(ln.values),
                            "change": ln.change,
                            "status": ln.status.value,
                            "held_by_other": ln.held_by_other,
                            "note": ln.note,
                            "drill": ln.drill.to_json() if ln.drill else None,
                        }
                        for ln in s.lines
                    ],
                    "subtotal": vals(s.subtotal),
                }
                for s in self.sections
            ],
            "totals": {k: vals(v) for k, v in self.totals.items()},
            "notes": [
                {
                    "code": n.code,
                    "severity": n.severity,
                    "text": n.text,
                    "line_keys": list(n.line_keys),
                }
                for n in self.notes
            ],
        }


@dataclass(frozen=True)
class Stamp:
    generated_at: dt.datetime
    data_state: str  # final | provisional
    to_date: bool
    incomplete: bool
    valuation_dates: dict[str, Any]
    result_hash: str

    def to_json(self) -> dict[str, Any]:
        return {
            "generated_at": self.generated_at.isoformat(),
            "data_state": self.data_state,
            "to_date": self.to_date,
            "incomplete": self.incomplete,
            "valuation_dates": self.valuation_dates,
            "result_hash": self.result_hash,
        }
