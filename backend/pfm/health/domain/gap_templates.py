"""Fixed-template gap sentences (research R9). Arithmetic facts only: no verb of action, no
product, no payment. A test scans every template and every generated string against DENY_LIST."""

from __future__ import annotations

import re
from decimal import Decimal

from pfm.health.domain.scoring import round_half_up
from pfm.health.domain.types import Key

TEMPLATES: dict[Key, str] = {
    Key.SAVINGS: "Savings rate reaches {target} with {change} more net savings a month.",
    Key.DEBT: "Loan repayments reach the {target} band when EMIs are {change} a month lower.",
    Key.LIQUIDITY: "Liquidity reaches {target} months with {change} more in available money.",
    Key.INVESTMENTS: (
        "The invested share reaches {target} with {change} more in investments, "
        "with total assets unchanged."
    ),
    Key.CREDIT_UTILISATION: "Card use reaches {target} when the amount used is {change} lower.",
    Key.INSURANCE_COVER: "Cover reaches {target} of the target when cover is {change} higher.",
    Key.CREDIT_SCORE: "The credit score reaches {target} points with {change} more points.",
    Key.GOAL_PROGRESS: "Goal progress reaches {target} with {change} more goals on track.",
}

DENY_LIST = [
    "should",
    "must",
    "consider",
    "try",
    "buy",
    "sell",
    "switch",
    "apply",
    "prepay",
    "transfer",
    "start",
    "stop",
    "cut",
    "reduce",
    "increase",
    "save",
    "invest",
    "pay",
    "open",
    "borrow",
    "take",
    "get",
    "recommend",
    "advise",
    "need",
    "cancel",
    "close",
    "move",
    "refinance",
]
_DENY = re.compile(r"\b(" + "|".join(DENY_LIST) + r")\b", re.IGNORECASE)


def violates(text: str) -> bool:
    return _DENY.search(text) is not None


def rupees(amount: Decimal) -> str:
    """₹3,00,690.00 with Indian digit grouping."""
    q = round_half_up(amount, 2)
    whole, frac = f"{abs(q):.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups: list[str] = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        groups.insert(0, head)
        whole = ",".join([*groups, tail])
    return f"{'-' if q < 0 else ''}₹{whole}.{frac}"


def percent(ratio: Decimal) -> str:
    return f"{round_half_up(ratio * 100, 1).normalize():f}%"


def plain(value: Decimal) -> str:
    return f"{round_half_up(value, 2).normalize():f}"


def statement(key: Key, threshold: Decimal, change: Decimal) -> str:
    target = plain(threshold) if key in (Key.LIQUIDITY, Key.CREDIT_SCORE) else percent(threshold)
    counted = key in (Key.CREDIT_SCORE, Key.GOAL_PROGRESS)
    amount = plain(change) if counted else rupees(change)
    return TEMPLATES[key].format(target=target, change=amount)
