"""Turns stored or computed documents into API shapes: money as the F01 `Money` object.

Stored documents keep money as plain decimal strings (R12); the API shows them as
`{"amount": "...", "currency": "INR"}`. Rates, ratios, scores and percentage-point differences stay
plain decimal strings. Which keys are money is a fixed, reviewed list.
"""

from __future__ import annotations

from typing import Any

CURRENCY = "INR"
MONEY_KEYS = frozenset(
    {
        "available_now",
        "accessible_with_notice",
        "emergency_target",
        "dues_30d",
        "tier_capacity",
        "forecast_capacity",
        "capacity",
        "shortfall",
        "reserve_shortfall",
        "forecast_shortfall",
        "outstanding_principal",
        "closing_amount",
        "amount",
        "charge",
        "new_emi",
        "interest_saved",
        "tax_effect",
        "unallocated",
        "charges",
        "emi_freed_monthly",
        "liquidity_kept",
        "disposable_income_change",
        "planned_amount",
        "recorded_amount",
        "monthly_extra",
        "remaining_80c",
        "emi_freed",
    }
)

# `tax_effect` is a status word on a cost profile and money on an allocation.
STATUS_WORDS = frozenset({"applied", "not_applicable", "unknown"})


def money(value: str) -> dict[str, str]:
    return {"amount": value, "currency": CURRENCY}


# Tuples of pairs in the stored documents (canonical JSON keeps order) are maps in the API.
PAIR_MAPS = frozenset({"normalised", "best_by_objective", "objective_weights"})


def _is_pairs(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(p, list) and len(p) == 2 for p in value)


def to_api(value: Any, key: str = "", parent: str = "") -> Any:
    """Recursively wrap money fields. `charge` is money on an allocation and a rate object on a
    cost profile (where it is a dict), so only strings are wrapped."""
    if isinstance(value, dict):
        return {k: to_api(v, k, key) for k, v in value.items()}
    if isinstance(value, list):
        if key in PAIR_MAPS and _is_pairs(value):
            return {str(k): to_api(v, "", key) for k, v in value}
        if key == "loans_closed":
            return [{"loan_id": p[0], "date": p[1]} for p in value]
        return [to_api(v, key, parent) for v in value]
    if (
        isinstance(value, str)
        and key in MONEY_KEYS
        and parent != "restrictions"
        and value not in STATUS_WORDS
    ):
        return money(value)
    return value


def doc(value: Any) -> dict[str, Any]:
    """`to_api` for a whole document (a dict)."""
    out: dict[str, Any] = to_api(value)
    return out
