"""Constants and small value types shared by the insurance domain (pure Python)."""

from __future__ import annotations

POLICY_TYPES = (
    "term_life",
    "endowment",
    "money_back",
    "ulip",
    "health_individual",
    "health_floater",
    "health_top_up",
    "health_super_top_up",
    "group_health",
    "group_life",
    "personal_accident",
    "critical_illness",
    "motor",
    "home",
    "gadget",
    "travel",
)
SAVINGS_TYPES = frozenset({"endowment", "money_back", "ulip"})
LIFE_TYPES = frozenset({"term_life", "group_life"})
HEALTH_BASE_TYPES = frozenset({"health_individual", "health_floater"})
HEALTH_TOP_UP_TYPES = frozenset({"health_top_up", "health_super_top_up"})
HEALTH_TYPES = HEALTH_BASE_TYPES | HEALTH_TOP_UP_TYPES | {"group_health"}
ASSET_TYPES = frozenset({"motor", "home", "gadget"})
PROVIDER_KINDS = ("self_paid", "employer", "complimentary")
FREQUENCIES = ("single", "monthly", "quarterly", "half_yearly", "yearly")
CLOSING_EVENTS = frozenset({"matured", "surrendered", "cancelled", "free_look_cancelled"})
EVENT_KINDS = (
    "lapse_confirmed",
    "revived",
    "matured",
    "surrendered",
    "cancelled",
    "free_look_cancelled",
    "survival_benefit",
    "partial_withdrawal",
    "renewed",
)
AREAS = ("details", "premiums", "claims", "documents", "nominees")
ALERT_TYPES = (
    "premium_unmatched",
    "lapse_risk_urgent",
    "may_have_lapsed",
    "renewal_30",
    "renewal_7",
    "stated_value_stale",
)


def treatment_for(policy_type: str) -> str:
    """Savings plans move money into a policy asset; everything else is spending."""
    return "savings" if policy_type in SAVINGS_TYPES else "protection"


class RuleError(ValueError):
    """A domain rule was broken; the message is plain language for the owner."""
