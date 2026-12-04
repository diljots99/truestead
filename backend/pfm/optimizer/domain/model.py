"""Value objects of the optimizer (data-model.md "Value objects").

Frozen dataclasses of `Decimal`, `date` and strings. Unknown is `None` (never zero) with a reason
where one is needed. `canonical()` turns any of them into the JSON-safe form used for storage and
hashing: money and rates as decimal strings, dates as ISO text, keys in a fixed order.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import hashlib
import json
import types
import typing
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Protocol

ZERO = Decimal(0)
ONE = Decimal(1)
CURRENCY = "INR"
ENGINE_VERSION = "1.0.0"

OBJECTIVES = ("interest_saved", "emi_freed", "loans_closed", "debt_free_date", "liquidity_kept")
DEFAULT_RANKING = OBJECTIVES  # the default order of the spec: interest first, liquidity last
REDUCE_TENURE = "reduce_tenure"
REDUCE_EMI = "reduce_emi"
NOT_APPLICABLE = "not_applicable"
OPTIONS = (REDUCE_TENURE, REDUCE_EMI, NOT_APPLICABLE)
KINDS = ("loan", "card_emi", "card_revolving")

DISCLAIMER = (
    "Guidance based on the figures and assumptions listed. Make any prepayment with your "
    "lender; Truestead does not move money."
)


def q2(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def q6(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)


# ---------------------------------------------------------------- the simulator contract (R3)


@dataclass(frozen=True)
class SimRow:
    due_date: dt.date
    interest: Decimal
    principal: Decimal
    closing: Decimal
    emi: Decimal


@dataclass(frozen=True)
class SimResult:
    rows: tuple[SimRow, ...]
    end_date: dt.date | None
    total_interest: Decimal
    baseline_end: dt.date | None
    baseline_interest: Decimal
    interest_saved: Decimal
    first_emi: Decimal
    new_emi: Decimal
    charge: Decimal  # prepayment charges including the tax on them
    charge_known: bool
    overpaid: Decimal = ZERO

    @property
    def closed(self) -> bool:
        return bool(self.rows) and self.rows[-1].closing == 0


class Simulator(Protocol):
    """F05's pure multi-prepayment function, reached through a port (the optimizer has no
    amortisation formula of its own)."""

    def simulate(
        self, state: dict[str, Any], prepayments: Sequence[tuple[dt.date, Decimal]], option: str
    ) -> SimResult: ...


# ---------------------------------------------------------------- the snapshot


@dataclass(frozen=True)
class Restrictions:
    lock_in_end: dt.date | None = None
    min_prepayment: Decimal | None = None
    max_per_prepayment: Decimal | None = None
    max_per_year: Decimal | None = None
    used_this_year: Decimal = ZERO
    permitted_options: tuple[str, ...] = (REDUCE_TENURE, REDUCE_EMI)


@dataclass(frozen=True)
class LoanState:
    loan_id: str
    kind: str
    label: str
    outstanding_principal: Decimal
    nominal_rate: Decimal  # fraction, 0.085 = 8.5%
    emi: Decimal
    remaining_months: int
    simulator_state: dict[str, Any]
    responsibility_share: Decimal | None = ONE
    legal_holder_note: str | None = None
    accrued_interest: Decimal | None = None
    rate_type: str = "fixed"
    next_due: dt.date | None = None
    charge_rate: Decimal | None = None  # fraction of the prepaid amount; None = not recorded
    gst_rate: Decimal = ZERO
    restrictions: Restrictions = field(default_factory=Restrictions)
    tax_category: str = "none"
    person_id: str | None = None
    data_status: str = "current"
    last_reconciled_on: dt.date | None = None


@dataclass(frozen=True)
class AssetHolding:
    asset_type: str
    amount: Decimal
    growth_rate: Decimal | None  # fraction per year, from F08 defaults


@dataclass(frozen=True)
class Liquidity:
    available_now: Decimal | None
    accessible_with_notice: Decimal | None
    notice_days: int | None = None
    holdings: tuple[AssetHolding, ...] = ()
    source_account_ids: tuple[str, ...] = ()
    status: str = "current"  # current | owner_entered | unavailable
    reason: str | None = None


@dataclass(frozen=True)
class Emergency:
    amount: Decimal | None
    months: int | None = None
    method: str = "goal"  # goal | computed
    confirm_needed: bool = False
    reason: str | None = None


@dataclass(frozen=True)
class Dues:
    amount: Decimal | None
    items: tuple[tuple[str, dt.date, Decimal | None], ...] = ()
    reason: str | None = None


@dataclass(frozen=True)
class LowPoint:
    day: dt.date
    balance: Decimal
    minimum: Decimal = ZERO


@dataclass(frozen=True)
class Forecast:
    status: str  # checked | unchecked
    low_path: tuple[LowPoint, ...] = ()
    monthly_surplus: tuple[tuple[dt.date, Decimal], ...] = ()
    disposable_income_monthly: Decimal | None = None
    reason: str | None = None


@dataclass(frozen=True)
class TaxPerson:
    person_id: str
    regime: str  # old | new
    marginal_rate: Decimal | None
    remaining_80c: Decimal | None = None


@dataclass(frozen=True)
class TaxLimit:
    head: str
    regime: str
    annual_limit: Decimal


@dataclass(frozen=True)
class Tax:
    persons: tuple[TaxPerson, ...] = ()
    limits: tuple[TaxLimit, ...] = ()
    rule_version: str = "tax_limits_v1"
    source: str = "unknown"  # f14 | owner_entered | unknown


@dataclass(frozen=True)
class DebtHealth:
    status: str  # current | unavailable
    monthly_income: Decimal | None = None
    monthly_emis: Decimal | None = None
    reason: str | None = None


@dataclass(frozen=True)
class InputSnapshot:
    as_of: dt.date
    loans: tuple[LoanState, ...]
    liquidity: Liquidity
    emergency: Emergency
    dues: Dues
    forecast: Forecast
    tax: Tax = field(default_factory=Tax)
    debt_health: DebtHealth = field(default_factory=lambda: DebtHealth("unavailable"))
    alternative_default: Decimal | None = None  # F08 weighted default, after tax; None = none
    notes: tuple[str, ...] = ()


# ---------------------------------------------------------------- the request


@dataclass(frozen=True)
class Override:
    loan_id: str
    amount: Decimal
    option: str | None = None


@dataclass(frozen=True)
class EvaluationRequest:
    mode: str = "lump_sum"  # lump_sum | monthly_extra
    amount: Decimal | None = None
    monthly_extra: Decimal | None = None
    owner_order: tuple[str, ...] = ()
    allocation_override: tuple[Override, ...] = ()
    objective_ranking: tuple[str, ...] = DEFAULT_RANKING
    objective_weights: tuple[tuple[str, Decimal], ...] = ()
    alternative_return: Decimal | None = None
    rollover: bool = True
    include_legal_view: bool = False


# ---------------------------------------------------------------- the result


@dataclass(frozen=True)
class Breach:
    reserve_shortfall: Decimal
    forecast_shortfall: Decimal
    first_breach_date: dt.date | None


@dataclass(frozen=True)
class CapacityResult:
    available_now: Decimal
    accessible_with_notice: Decimal
    notice_days: int | None
    emergency_target: Decimal
    emergency_target_method: str
    emergency_target_confirm_needed: bool
    dues_30d: Decimal
    tier_capacity: Decimal
    forecast_capacity: Decimal | None
    forecast_reason: str | None
    capacity: Decimal
    limiting_date: dt.date | None
    limiting_reason: str  # tier | forecast | none
    shortfall: Decimal
    breach: Breach | None
    unknown_parts: tuple[str, ...] = ()
    disclaimer: str = DISCLAIMER


@dataclass(frozen=True)
class Charge:
    rate: Decimal | None
    gst_rate: Decimal
    rate_on_amount: Decimal | None


@dataclass(frozen=True)
class Eligibility:
    status: str  # eligible | not_eligible
    reason: str | None = None
    eligible_from: dt.date | None = None


@dataclass(frozen=True)
class LoanCostProfile:
    loan_id: str
    kind: str
    label: str
    nominal_rate: Decimal
    effective_rate: Decimal
    tax_effect: str  # applied | not_applicable | unknown
    tax_note: str | None
    charge: Charge
    eligibility: Eligibility
    outstanding_principal: Decimal
    closing_amount: Decimal
    net_saving_per_rupee: Decimal | None
    alternative_difference_pp: Decimal | None
    data_status: str
    responsibility_share: Decimal | None
    legal_holder_note: str | None
    last_reconciled_on: dt.date | None
    restrictions: dict[str, Any]
    note: str | None = None


@dataclass(frozen=True)
class OptionEffect:
    option: str
    new_emi: Decimal
    new_payoff_date: dt.date | None
    interest_saved: Decimal
    emi_freed_monthly: Decimal


@dataclass(frozen=True)
class Allocation:
    loan_id: str
    amount: Decimal
    charge: Decimal
    option: str
    closes_loan: bool
    new_payoff_date: dt.date | None
    new_emi: Decimal
    interest_saved: Decimal
    tax_effect: Decimal
    options: tuple[OptionEffect, ...] = ()


@dataclass(frozen=True)
class Totals:
    interest_saved: Decimal
    charges: Decimal
    emi_freed_monthly: Decimal
    emi_freed_from: dt.date | None
    loans_closed: tuple[tuple[str, dt.date], ...]
    debt_free_date: dt.date | None
    liquidity_kept: Decimal


@dataclass(frozen=True)
class MonthFlag:
    month: dt.date
    status: str  # shortfall | not_checked


@dataclass(frozen=True)
class StrategyResult:
    id: str
    name: str
    allocations: tuple[Allocation, ...]
    unallocated: Decimal
    totals: Totals
    normalised: tuple[tuple[str, Decimal], ...] = ()
    weighted_score: Decimal = ZERO
    disposable_income_change: Decimal | None = None
    debt_component_change: Decimal | None = None
    effects_reason: str | None = None
    monthly_flags: tuple[MonthFlag, ...] = ()
    note: str | None = None


@dataclass(frozen=True)
class GivesUp:
    objective: str
    best_strategy_id: str
    gap: str


@dataclass(frozen=True)
class Proposal:
    strategy_id: str
    why: tuple[str, ...]
    gives_up: tuple[GivesUp, ...]


@dataclass(frozen=True)
class Assumption:
    kind: str
    text: str


@dataclass(frozen=True)
class AlternativeReturn:
    value: Decimal
    source: str  # f08_default | owner_override
    label: str = "An assumption for comparison, not a forecast or a recommendation."


@dataclass(frozen=True)
class Result:
    as_of: dt.date
    capacity: CapacityResult
    loan_costs: tuple[LoanCostProfile, ...]
    strategies: tuple[StrategyResult, ...]
    best_by_objective: tuple[tuple[str, str], ...]
    proposal: Proposal | None
    trade_offs: tuple[str, ...]
    assumptions: tuple[Assumption, ...]
    flags: tuple[str, ...]
    alternative_return: AlternativeReturn | None = None
    engine_version: str = ENGINE_VERSION
    disclaimer: str = DISCLAIMER


# ---------------------------------------------------------------- canonical JSON (R12)


def canonical(value: Any) -> Any:
    """The JSON-safe form: decimals and dates as strings, dataclasses as ordered dicts."""
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {f.name: canonical(getattr(value, f.name)) for f in dataclasses.fields(value)}
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, dt.date):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(k): canonical(v) for k, v in sorted(value.items(), key=lambda kv: str(kv[0]))}
    if isinstance(value, (list, tuple)):
        return [canonical(v) for v in value]
    if isinstance(value, bool) or value is None or isinstance(value, (int, str)):
        return value
    raise TypeError(f"Not a canonical value: {type(value).__name__}")


def canonical_json(value: Any) -> str:
    return json.dumps(canonical(value), separators=(",", ":"), sort_keys=False)


def inputs_hash(snapshot: InputSnapshot, request: EvaluationRequest) -> str:
    """SHA-256 of the canonical JSON of the snapshot (loans sorted by id) and the request."""
    ordered = dataclasses.replace(snapshot, loans=tuple(sorted(snapshot.loans, key=_loan_id)))
    return hashlib.sha256(
        (canonical_json(ordered) + "\n" + canonical_json(request)).encode()
    ).hexdigest()


def _loan_id(loan: LoanState) -> str:
    return loan.loan_id


class InvalidRequest(ValueError):
    """The request can't be evaluated as given (a message for the owner)."""


class SimulationUnavailable(Exception):
    """A loan's schedule can't be worked out (inputs missing); the reason is user-facing."""


# ---------------------------------------------------------------- restoring stored documents


def restore(cls: Any, data: Any) -> Any:
    """Rebuild a value object (or a field of one) from its canonical JSON form."""
    origin = typing.get_origin(cls)
    args = typing.get_args(cls)
    if data is None:
        return None
    if origin in (typing.Union, types.UnionType):
        inner = next(a for a in args if a is not type(None))
        return restore(inner, data)
    if origin is tuple:
        if len(args) == 2 and args[1] is Ellipsis:
            return tuple(restore(args[0], x) for x in data)
        return tuple(restore(a, x) for a, x in zip(args, data, strict=True))
    if origin is dict or cls is dict:
        return dict(data)
    if cls is Decimal:
        return Decimal(data)
    if cls is dt.date:
        return dt.date.fromisoformat(data)
    if dataclasses.is_dataclass(cls):
        hints = typing.get_type_hints(cls)
        return cls(  # type: ignore[operator]
            **{
                f.name: restore(hints[f.name], data[f.name])
                for f in dataclasses.fields(cls)
                if f.name in data
            }
        )
    return data
