"""Rule conditions, specificity and resolution (research R3). Pure Python, no database."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from pfm.categorisation.domain import normalise as n

KINDS = (
    "upi_id_equals",
    "payee_equals",
    "payee_contains",
    "narration_contains",
    "account_is",
    "direction_is",
    "amount_between",
)
SCORES = {
    "upi_id_equals": 100,
    "payee_equals": 80,
    "payee_contains": 50,
    "narration_contains": 30,
    "account_is": 15,
    "direction_is": 5,
}


class InvalidConditions(ValueError):
    pass


@dataclass(frozen=True)
class Facts:
    """What the engine knows about one line (research R2)."""

    amount: Decimal
    direction: str  # debit | credit
    account_id: uuid.UUID | None = None
    narration: str = ""
    payee_names: tuple[str, ...] = ()  # the payee name and aliases, any form
    vpa: str = ""


def validate(conditions: Any) -> list[dict[str, Any]]:
    if not isinstance(conditions, list) or not conditions:
        raise InvalidConditions("A rule needs at least one condition.")
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for cond in conditions:
        kind = cond.get("kind") if isinstance(cond, dict) else None
        if kind not in KINDS:
            raise InvalidConditions(f"Unknown condition: {kind}.")
        if kind in seen and kind != "narration_contains":
            raise InvalidConditions(f"Use {kind} only once.")
        seen.add(kind)
        out.append(_check(kind, cond))
    return out


def _check(kind: str, cond: dict[str, Any]) -> dict[str, Any]:
    if kind == "amount_between":
        low, high = cond.get("min"), cond.get("max")
        if low is None and high is None:
            raise InvalidConditions("Give a lowest or highest amount.")
        low_d = Decimal(str(low)) if low is not None else None
        high_d = Decimal(str(high)) if high is not None else None
        if low_d is not None and high_d is not None and low_d > high_d:
            raise InvalidConditions("The lowest amount is above the highest.")
        return {
            "kind": kind,
            "min": str(low_d) if low_d is not None else None,
            "max": str(high_d) if high_d is not None else None,
        }
    value = str(cond.get("value", "")).strip()
    if not value:
        raise InvalidConditions(f"{kind} needs a value.")
    if kind == "direction_is" and value not in ("debit", "credit"):
        raise InvalidConditions("Direction is debit or credit.")
    return {"kind": kind, "value": value}


def specificity(conditions: list[dict[str, Any]]) -> int:
    total = 0
    for cond in conditions:
        kind = cond["kind"]
        if kind == "amount_between":
            total += 25 if cond.get("min") is not None and cond.get("max") is not None else 15
        elif kind == "narration_contains":
            total += SCORES[kind] + 2 * (len(n.tokens(cond["value"])) - 1)
        else:
            total += SCORES[kind]
    return total


def condition_holds(cond: dict[str, Any], facts: Facts) -> bool:
    kind = cond["kind"]
    if kind == "upi_id_equals":
        return bool(facts.vpa) and n.normalise_vpa(cond["value"]) == n.normalise_vpa(facts.vpa)
    if kind == "payee_equals":
        want = n.normalise_payee(cond["value"])
        return any(n.normalise_payee(p) == want for p in facts.payee_names)
    if kind == "payee_contains":
        return any(n.contains_tokens(p, cond["value"]) for p in facts.payee_names)
    if kind == "narration_contains":
        return n.contains_tokens(facts.narration, cond["value"])
    if kind == "account_is":
        return facts.account_id is not None and str(facts.account_id) == cond["value"]
    if kind == "direction_is":
        return facts.direction == cond["value"]  # type: ignore[no-any-return]
    low, high = cond.get("min"), cond.get("max")
    return (low is None or facts.amount >= Decimal(low)) and (
        high is None or facts.amount <= Decimal(high)
    )


@dataclass(frozen=True)
class CompiledRule:
    id: uuid.UUID
    name: str
    conditions: list[dict[str, Any]]
    category_id: uuid.UUID | None
    tier: int  # 1 owner / learned / assistant, 2 starter
    specificity: int
    pinned_rank: int | None = None
    conflict_flag: bool = False
    split_parts: list[dict[str, Any]] | None = None
    key: str = ""

    def matches(self, facts: Facts) -> bool:
        return all(condition_holds(c, facts) for c in self.conditions)


@dataclass
class Resolution:
    winner: CompiledRule | None = None
    candidates: list[CompiledRule] = field(default_factory=list)
    tied: bool = False


def resolve(rules: list[CompiledRule], facts: Facts) -> Resolution:
    matched = [r for r in rules if r.matches(facts)]
    if not matched:
        return Resolution()
    tier = min(r.tier for r in matched)
    pool = [r for r in matched if r.tier == tier]
    pinned = [r for r in pool if r.pinned_rank is not None]
    if pinned:
        best = min(r.pinned_rank for r in pinned)  # type: ignore[type-var]
        pool = [r for r in pinned if r.pinned_rank == best]
    top = max(r.specificity for r in pool)
    pool = sorted((r for r in pool if r.specificity == top), key=lambda r: str(r.id))
    categories = {(r.category_id, str(r.split_parts)) for r in pool}
    if len(categories) > 1:
        return Resolution(candidates=pool, tied=True)
    return Resolution(winner=pool[0], candidates=pool)
