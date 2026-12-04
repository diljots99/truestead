"""Value objects of the forecast engine (research R2, R3). Pure Python; money is `Decimal` only.

A `Snapshot` is everything the engine needs. It is immutable, serialises to canonical JSON (sorted
keys, decimal strings) and hashes with SHA-256, so any run can be replayed (FR-007, SC-001).
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import hashlib
import json
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

ENGINE_VERSION = "1.0.0"
CENT = Decimal("0.01")
ZERO = Decimal(0)

SOURCE_KINDS = (
    "recurring",
    "emi",
    "card_bill",
    "card_emi",
    "obligation",
    "sip",
    "deposit_maturity",
    "owner_planned",
    "owner_rent",
    "variable_spend",
)
COMMITMENT_CLASSES = ("committed", "investing", "everyday", "other")


def q2(value: Decimal) -> Decimal:
    """The one rounding boundary of the engine: currency scale, ROUND_HALF_UP."""
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class Parameters:
    spend_history_months: int = 6
    outlier_multiple: Decimal = Decimal(3)
    salary_window_days: int = 3
    stale_days: int = 35
    late_income_sensitivity_days: int = 7
    daily_months: int = 6
    total_months: int = 12


@dataclass(frozen=True)
class AccountState:
    id: str
    name: str
    currency: str
    balance: Decimal | None
    as_of: dt.date | None
    fact_status: str = "verified"  # verified | derived
    minimums: tuple[tuple[dt.date, Decimal], ...] = ()  # (effective_from, minimum)
    legal_share: Decimal = Decimal(1)
    responsibility_share: Decimal = Decimal(1)
    rate_to_inr: Decimal | None = Decimal(1)
    is_cash: bool = False
    reconciled_through: dt.date | None = None
    last_cash_count: dt.date | None = None

    def minimum_on(self, day: dt.date) -> Decimal:
        value = ZERO
        for effective, minimum in sorted(self.minimums):
            if effective <= day:
                value = minimum
        return value


@dataclass(frozen=True)
class ExpectedItem:
    date: dt.date
    account_id: str
    direction: str  # in | out
    amount: Decimal | None  # None = unknown: listed, never counted as zero (R4)
    source_kind: str
    source_ref: str
    label: str
    low: Decimal | None = None
    high: Decimal | None = None
    exactness: str = "exact"  # exact | estimated
    commitment_class: str = "other"
    expense_amount: Decimal = ZERO
    income_amount: Decimal = ZERO
    period_months: int = 1
    is_salary: bool = False
    fulfilled: bool = False
    paid_early: bool = False

    def low_amount(self) -> Decimal:
        assert self.amount is not None
        return self.amount if self.low is None else self.low

    def high_amount(self) -> Decimal:
        assert self.amount is not None
        return self.amount if self.high is None else self.high


@dataclass(frozen=True)
class SpendEntry:
    """One liquid- or card-funded everyday spend from the categorised ledger (F04 spend_history)."""

    entry_id: str
    date: dt.date
    category_id: str
    account_id: str
    funding: str  # liquid | card
    amount: Decimal


@dataclass(frozen=True)
class Snapshot:
    as_of: dt.date
    accounts: tuple[AccountState, ...]
    items: tuple[ExpectedItem, ...]
    spend_entries: tuple[SpendEntry, ...] = ()
    included_outliers: tuple[str, ...] = ()
    not_tracked: tuple[str, ...] = ()
    actual_savings_ytd: Decimal | None = None
    net_worth: Decimal | None = None
    loan_outstanding_now: Decimal | None = None
    loan_outstanding_6m: Decimal | None = None


# ---------------------------------------------------------------- result records


@dataclass(frozen=True)
class Projected:
    item_date: dt.date
    account_id: str
    direction: str
    amount: Decimal
    low_amount: Decimal
    high_amount: Decimal
    exactness: str
    status: str  # expected | late | overdue
    source_kind: str
    source_ref: str
    label: str
    commitment_class: str
    expense_amount: Decimal
    income_amount: Decimal
    period_months: int = 1
    is_salary: bool = False


@dataclass(frozen=True)
class BalanceRow:
    series: str  # account | total_responsibility | total_legal
    account_id: str | None
    day: dt.date
    granularity: str  # day | month_end
    expected: Decimal
    low: Decimal
    high: Decimal
    lowest_in_period: Decimal | None = None


@dataclass(frozen=True)
class Suggestion:
    covered: bool
    amount: Decimal
    from_account_id: str | None
    by_date: dt.date
    text: str
    largest_headroom: Decimal = ZERO


@dataclass(frozen=True)
class Flag:
    account_id: str
    kind: str  # negative | below_minimum
    first_breach_date: dt.date
    last_breach_date: dt.date
    shortfall: Decimal
    lowest_balance: Decimal
    threshold: Decimal
    cause_source_ref: str
    cause_label: str
    cause_amount: Decimal
    surplus_accounts: tuple[tuple[str, Decimal], ...] = ()
    suggestion: Suggestion | None = None


@dataclass(frozen=True)
class SpendingEstimate:
    category_id: str
    funding: str
    months_used: int
    typical_monthly: Decimal
    low_monthly: Decimal
    high_monthly: Decimal
    outlier_entry_ids: tuple[str, ...] = ()
    included_outlier_entry_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class DisposableLine:
    label: str
    source_ref: str
    source_kind: str
    amount: Decimal


@dataclass(frozen=True)
class DisposableMonth:
    month: str
    view: str  # actual_month | monthly_equivalent
    income: Decimal
    committed: Decimal
    disposable: Decimal
    committed_items: tuple[DisposableLine, ...]
    investing: tuple[DisposableLine, ...]


@dataclass(frozen=True)
class SavingsMonth:
    month: str
    income: Decimal
    expense: Decimal
    everyday: Decimal
    savings: Decimal
    savings_low: Decimal
    savings_high: Decimal


@dataclass(frozen=True)
class YearEnd:
    fy_end: dt.date
    actual: Decimal | None
    projected: Decimal
    projected_low: Decimal
    projected_high: Decimal
    total: Decimal | None


@dataclass(frozen=True)
class Position:
    horizon: dt.date
    net_worth: Decimal | None
    net_worth_low: Decimal | None
    net_worth_high: Decimal | None
    liquid_money: Decimal
    loan_outstanding: Decimal | None


@dataclass(frozen=True)
class Horizon:
    key: str  # d30 d60 d90 m6 m12
    day: dt.date
    expected: Decimal
    low: Decimal
    high: Decimal


@dataclass(frozen=True)
class Assumption:
    key: str
    kind: str
    text: str
    value: str = ""
    source_ref: str = ""
    as_of: dt.date | None = None


@dataclass(frozen=True)
class Warning:
    code: str
    text: str
    account_id: str | None = None


@dataclass(frozen=True)
class Result:
    as_of: dt.date
    engine_version: str
    items: tuple[Projected, ...] = ()
    unknown_items: tuple[Projected, ...] = ()
    balances: tuple[BalanceRow, ...] = ()
    flags: tuple[Flag, ...] = ()
    spending: tuple[SpendingEstimate, ...] = ()
    everyday_monthly: tuple[tuple[str, str, Decimal, Decimal, Decimal], ...] = ()
    disposable: tuple[DisposableMonth, ...] = ()
    savings: tuple[SavingsMonth, ...] = ()
    year_end: YearEnd | None = None
    position: Position | None = None
    headline: tuple[Horizon, ...] = ()
    assumptions: tuple[Assumption, ...] = ()
    warnings: tuple[Warning, ...] = ()
    extra: dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------- canonical serialisation


def to_plain(value: Any) -> Any:
    """Plain JSON data. Decimals become strings; floats are refused (R2)."""
    if isinstance(value, float):
        raise TypeError("floats are not allowed in forecast data")
    if value is None or isinstance(value, bool | int | str):
        return value
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, dt.date):
        return value.isoformat()
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {f.name: to_plain(getattr(value, f.name)) for f in dataclasses.fields(value)}
    if isinstance(value, dict):
        return {str(k): to_plain(v) for k, v in value.items()}
    if isinstance(value, tuple | list):
        return [to_plain(v) for v in value]
    raise TypeError(f"cannot serialise {type(value).__name__}")


def _item_key(item: ExpectedItem) -> tuple[Any, ...]:
    return (
        item.date,
        item.account_id,
        item.source_kind,
        item.source_ref,
        item.direction,
        item.amount if item.amount is not None else Decimal(-1),
    )


def canonical_snapshot(snapshot: Snapshot, parameters: Parameters) -> dict[str, Any]:
    """The snapshot with every collection in a total order, so reordering changes nothing."""
    ordered = dataclasses.replace(
        snapshot,
        accounts=tuple(sorted(snapshot.accounts, key=lambda a: a.id)),
        items=tuple(sorted(snapshot.items, key=_item_key)),
        spend_entries=tuple(sorted(snapshot.spend_entries, key=lambda e: (e.date, e.entry_id))),
        included_outliers=tuple(sorted(snapshot.included_outliers)),
        not_tracked=tuple(sorted(snapshot.not_tracked)),
    )
    return {"snapshot": to_plain(ordered), "parameters": to_plain(parameters)}


def canonical_json(snapshot: Snapshot, parameters: Parameters) -> str:
    return json.dumps(
        canonical_snapshot(snapshot, parameters), sort_keys=True, separators=(",", ":")
    )


def snapshot_hash(snapshot: Snapshot, parameters: Parameters) -> str:
    return hashlib.sha256(canonical_json(snapshot, parameters).encode()).hexdigest()


def result_json(result: Result) -> str:
    return json.dumps(to_plain(result), sort_keys=True, separators=(",", ":"))


# ---------------------------------------------------------------- loading a stored snapshot


def _d(value: Any) -> dt.date | None:
    return None if value is None else dt.date.fromisoformat(value)


def _dec(value: Any) -> Decimal | None:
    return None if value is None else Decimal(value)


def snapshot_from_plain(data: dict[str, Any]) -> tuple[Snapshot, Parameters]:
    """Inverse of `canonical_snapshot` (replay, scenarios, back-tests)."""
    s = data["snapshot"]
    p = data["parameters"]
    accounts = tuple(
        AccountState(
            id=a["id"],
            name=a["name"],
            currency=a["currency"],
            balance=_dec(a["balance"]),
            as_of=_d(a["as_of"]),
            fact_status=a["fact_status"],
            minimums=tuple((dt.date.fromisoformat(m[0]), Decimal(m[1])) for m in a["minimums"]),
            legal_share=Decimal(a["legal_share"]),
            responsibility_share=Decimal(a["responsibility_share"]),
            rate_to_inr=_dec(a["rate_to_inr"]),
            is_cash=a["is_cash"],
            reconciled_through=_d(a["reconciled_through"]),
            last_cash_count=_d(a["last_cash_count"]),
        )
        for a in s["accounts"]
    )
    items = tuple(
        ExpectedItem(
            date=dt.date.fromisoformat(i["date"]),
            account_id=i["account_id"],
            direction=i["direction"],
            amount=_dec(i["amount"]),
            source_kind=i["source_kind"],
            source_ref=i["source_ref"],
            label=i["label"],
            low=_dec(i["low"]),
            high=_dec(i["high"]),
            exactness=i["exactness"],
            commitment_class=i["commitment_class"],
            expense_amount=Decimal(i["expense_amount"]),
            income_amount=Decimal(i["income_amount"]),
            period_months=i["period_months"],
            is_salary=i["is_salary"],
            fulfilled=i["fulfilled"],
            paid_early=i["paid_early"],
        )
        for i in s["items"]
    )
    spend = tuple(
        SpendEntry(
            e["entry_id"],
            dt.date.fromisoformat(e["date"]),
            e["category_id"],
            e["account_id"],
            e["funding"],
            Decimal(e["amount"]),
        )
        for e in s["spend_entries"]
    )
    snapshot = Snapshot(
        as_of=dt.date.fromisoformat(s["as_of"]),
        accounts=accounts,
        items=items,
        spend_entries=spend,
        included_outliers=tuple(s["included_outliers"]),
        not_tracked=tuple(s["not_tracked"]),
        actual_savings_ytd=_dec(s["actual_savings_ytd"]),
        net_worth=_dec(s["net_worth"]),
        loan_outstanding_now=_dec(s["loan_outstanding_now"]),
        loan_outstanding_6m=_dec(s["loan_outstanding_6m"]),
    )
    parameters = Parameters(
        spend_history_months=p["spend_history_months"],
        outlier_multiple=Decimal(p["outlier_multiple"]),
        salary_window_days=p["salary_window_days"],
        stale_days=p["stale_days"],
        late_income_sensitivity_days=p["late_income_sensitivity_days"],
        daily_months=p["daily_months"],
        total_months=p["total_months"],
    )
    return snapshot, parameters
