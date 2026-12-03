"""Versioned, allow-listed message templates (research R10, FR-019, SC-006).

A message is built only from this registry. The only placeholders that exist are the item count,
a relative day phrase and, when the channel opted in, a payee name and an amount. There is no
placeholder for an account, card, consumer or mandate number, so a template cannot carry one.
Whatever text a placeholder receives is sanitised, so even a payee label typed with a long digit
run cannot leak a number.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass
from decimal import Decimal

TEMPLATE_VERSION = 1
_DIGITS = re.compile(r"\d[\d\s-]{4,}\d")
_PAN = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
DEEP_LINK = {
    "bill_reminder": "/upcoming",
    "overdue": "/upcoming",
    "low_balance": "/upcoming",
    "renewal_trial": "/subscriptions",
    "subscription": "/subscriptions",
    "budget": "/alerts",
    "unusual_spending": "/alerts",
    "import_result": "/alerts",
}
# Placeholders each template may use. Anything else is refused at build time.
ALLOWED = {"count", "when", "payee", "amount"}
_TITLES = {
    "bill_reminder": "Bill reminder",
    "overdue": "Overdue",
    "low_balance": "Auto-debit may bounce",
    "renewal_trial": "Renewal or trial ending",
    "subscription": "Subscription update",
    "budget": "Budget update",
    "unusual_spending": "Unusual spending",
    "import_result": "Import finished",
}
_ONE = {
    "bill_reminder": "{payee}A bill is due {when}.{amount}",
    "overdue": "{payee}A bill is overdue (due {when}).{amount}",
    "low_balance": "{payee}An auto-debit is due {when} and the balance may not cover it.{amount}",
    "renewal_trial": "{payee}A renewal or trial ends {when}.{amount}",
    "subscription": "{payee}A subscription needs your attention.{amount}",
    "budget": "A budget needs your attention.",
    "unusual_spending": "Some spending looks unusual.",
    "import_result": "An import has finished.",
}
_MANY = {
    "bill_reminder": "{count} bills are due soon.",
    "overdue": "{count} bills are overdue.",
    "low_balance": "{count} auto-debits may not be covered.",
    "renewal_trial": "{count} renewals or trials are ending.",
    "subscription": "{count} subscription updates need attention.",
    "budget": "{count} budget updates need attention.",
    "unusual_spending": "{count} spending items look unusual.",
    "import_result": "{count} imports have finished.",
}


@dataclass(frozen=True)
class ItemFacts:
    """What may be said about one item. `payee` and `amount` are used only on opt-in."""

    due_date: dt.date | None = None
    payee: str | None = None
    amount: Decimal | None = None


@dataclass(frozen=True)
class Message:
    title: str
    body: str
    deep_link: str


def sanitise(text: str) -> str:
    """Remove long digit runs and tax-id patterns from free text."""
    return _PAN.sub("…", _DIGITS.sub("…", text))[:60]


def when_phrase(due: dt.date | None, today: dt.date) -> str:
    if due is None:
        return "soon"
    delta = (due - today).days
    if delta == 0:
        return "today"
    if delta == 1:
        return "tomorrow"
    if delta > 1:
        return f"in {delta} days"
    if delta == -1:
        return "yesterday"
    return f"{-delta} days ago"


def _amount(amount: Decimal) -> str:
    return f" Amount: ₹{amount:,.2f}."


def render(
    alert_type: str, items: list[ItemFacts], today: dt.date, include_amounts: bool
) -> Message:
    """Build the message for one or many items of one alert type."""
    if alert_type not in _TITLES:
        raise ValueError(f"No template for {alert_type}")
    link = DEEP_LINK[alert_type]
    if len(items) != 1:
        return Message(_TITLES[alert_type], _MANY[alert_type].format(count=len(items)), link)
    item = items[0]
    payee = f"{sanitise(item.payee)}: " if include_amounts and item.payee else ""
    amount = _amount(item.amount) if include_amounts and item.amount is not None else ""
    body = _ONE[alert_type].format(
        payee=payee, when=when_phrase(item.due_date, today), amount=amount
    )
    return Message(_TITLES[alert_type], body, link)
