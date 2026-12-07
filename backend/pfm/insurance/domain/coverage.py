"""Coverage facts and targets (research R11, R12). Facts only: no product, insurer or amount to buy.

Base, top-up and employer cover are listed separately and never summed (plan Q5).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from pfm.insurance.domain.types import (
    ASSET_TYPES,
    HEALTH_BASE_TYPES,
    HEALTH_TOP_UP_TYPES,
    LIFE_TYPES,
    SAVINGS_TYPES,
)

UNKNOWN = None
MONEY_STEP = Decimal("0.01")


@dataclass(frozen=True)
class CoverPolicy:
    policy_id: str
    policy_type: str
    provider_kind: str
    sum_assured: Decimal | None
    deductible: Decimal | None
    active: bool
    insured_person_ids: tuple[str, ...]
    asset_ids: tuple[str, ...] = ()
    asset_labels: tuple[str, ...] = ()
    term_end: dt.date | None = None
    condition_text: str | None = None
    label: str = ""


@dataclass(frozen=True)
class CoverLine:
    policy_id: str
    label: str
    kind: str  # base | top_up | employer | savings_plan | term | accident | critical_illness
    sum_assured: Decimal | None
    note: str


@dataclass(frozen=True)
class PersonCover:
    person_id: str
    life: tuple[CoverLine, ...]
    health: tuple[CoverLine, ...]
    personal_accident: tuple[CoverLine, ...]
    critical_illness: tuple[CoverLine, ...]
    no_health_cover: bool


@dataclass(frozen=True)
class AssetCover:
    asset_key: str
    label: str
    insured: bool
    policy_ids: tuple[str, ...]
    until: dt.date | None
    uninsured_since: dt.date | None
    note: str


def _line(p: CoverPolicy, kind: str, note: str = "") -> CoverLine:
    return CoverLine(p.policy_id, p.label, kind, p.sum_assured, note)


def person_cover(person_id: str, policies: list[CoverPolicy]) -> PersonCover:
    life: list[CoverLine] = []
    health: list[CoverLine] = []
    accident: list[CoverLine] = []
    critical: list[CoverLine] = []
    for p in policies:
        if not p.active or person_id not in p.insured_person_ids:
            continue
        t = p.policy_type
        if t in LIFE_TYPES:
            life.append(
                _line(p, "term" if t == "term_life" else "employer", p.condition_text or "")
            )
        elif t in SAVINGS_TYPES:
            life.append(
                _line(p, "savings_plan", "Savings plan: its sum assured is not pure protection.")
            )
        elif t in HEALTH_BASE_TYPES:
            health.append(
                _line(p, "base", "Shared by all insured members." if t == "health_floater" else "")
            )
        elif t in HEALTH_TOP_UP_TYPES:
            above = (
                f"Pays above a deductible of {p.deductible}."
                if p.deductible is not None
                else "Deductible not recorded."
            )
            health.append(_line(p, "top_up", above))
        elif t == "group_health":
            health.append(
                _line(p, "employer", f"Depends on employment. {p.condition_text or ''}".strip())
            )
        elif t == "personal_accident":
            accident.append(_line(p, "accident"))
        elif t == "critical_illness":
            critical.append(_line(p, "critical_illness"))
    return PersonCover(
        person_id,
        tuple(life),
        tuple(health),
        tuple(accident),
        tuple(critical),
        no_health_cover=not any(line.kind in ("base", "top_up", "employer") for line in health),
    )


def asset_cover(key: str, label: str, policies: list[CoverPolicy], today: dt.date) -> AssetCover:
    """An asset is insured when an active policy linked to it has a term that has not ended."""
    linked = [
        p
        for p in policies
        if p.policy_type in ASSET_TYPES and (key in p.asset_ids or label in p.asset_labels)
    ]
    live = [p for p in linked if p.active and (p.term_end is None or p.term_end >= today)]
    if live:
        ends = [p.term_end for p in live if p.term_end]
        return AssetCover(
            key,
            label,
            True,
            tuple(p.policy_id for p in live),
            max(ends) if ends else None,
            None,
            "",
        )
    ended = [p.term_end for p in linked if p.term_end]
    since = max(ended) + dt.timedelta(days=1) if ended else None
    note = (
        "Motor insurance is required by law."
        if any(p.policy_type == "motor" for p in linked)
        else ""
    )
    return AssetCover(key, label, False, (), None, since, note)


def excluded_note(policies: list[CoverPolicy]) -> list[str]:
    """Active policies left out of totals because their sum insured or term is Unknown."""
    return [p.policy_id for p in policies if p.active and p.sum_assured is None]


@dataclass(frozen=True)
class TargetResult:
    amount: Decimal | None
    missing: tuple[str, ...]  # the inputs that are Unknown, named
    label: str


def target_amount(
    *,
    basis: str,
    parameter: Decimal,
    scope: str,
    income: Decimal | None,
    loans: Decimal | None,
    people: int = 1,
    source: str = "owner",
) -> TargetResult:
    """The target from the owner's chosen parameter. Unknown inputs make the target Unknown."""
    label = "Your target" if source == "owner" else "Common rule of thumb, adopted by the owner"
    missing: list[str] = []
    amount: Decimal | None
    if basis == "fixed_amount_per_family" or basis == "fixed_amount":
        amount = parameter
    elif basis == "fixed_amount_per_person":
        amount = parameter * (people if scope == "family" else 1)
    elif basis == "income_multiple":
        if income is None:
            missing.append("annual income")
        amount = None if income is None else parameter * income
    elif basis == "income_multiple_plus_loans":
        if income is None:
            missing.append("annual income")
        if loans is None:
            missing.append("outstanding loans")
        amount = None if missing else parameter * income + loans  # type: ignore[operator]
    else:
        raise ValueError(basis)
    if amount is not None:
        amount = amount.quantize(MONEY_STEP, ROUND_HALF_UP)
    return TargetResult(amount, tuple(missing), label)


def difference(target: Decimal | None, cover: Decimal | None) -> Decimal | None:
    return None if target is None or cover is None else target - cover


def within_rule(value: Decimal, min_value: Decimal, max_value: Decimal) -> bool:
    return min_value <= value <= max_value
