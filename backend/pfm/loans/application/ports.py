"""Ports F05 uses to reach features that may not exist yet (contracts/ports.md). Each has a null
adapter, so loans work on their own; the real adapters are installed by `wiring.connect()`."""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from pfm.common import events
from pfm.loans.application import events as loan_events


@dataclass(frozen=True)
class GoldValue:
    value: Decimal
    rate_per_gram: Decimal
    rate_date: dt.date


class GoldValuation(Protocol):
    def value(
        self, weight_grams: Decimal, karat: int | None, fineness: int | None, as_of: dt.date
    ) -> GoldValue | None:
        """The pledge's value, or None when there is no rate (Unknown, never zero)."""


@dataclass(frozen=True)
class CardEmiPlan:
    plan_id: uuid.UUID
    card_name: str
    lender: str | None
    remaining_principal: Decimal
    emi: Decimal | None
    remaining_instalments: int | None
    next_due_date: dt.date | None
    status: str


class CardEmiSource(Protocol):
    def list(self, as_of: dt.date) -> list[CardEmiPlan]: ...


class AlertPublisher(Protocol):
    def publish(self, event: object) -> None: ...


class NullGoldValuation:
    def value(
        self, weight_grams: Decimal, karat: int | None, fineness: int | None, as_of: dt.date
    ) -> GoldValue | None:
        return None


class NullCardEmiSource:
    def list(self, as_of: dt.date) -> list[CardEmiPlan]:
        return []


class EventAlertPublisher:
    """Publishes through the in-process event bus; F10 subscribes."""

    def publish(self, event: object) -> None:
        events.publish(event)


_gold: GoldValuation = NullGoldValuation()
_cards: CardEmiSource = NullCardEmiSource()
_alerts: AlertPublisher = EventAlertPublisher()


def gold() -> GoldValuation:
    return _gold


def cards() -> CardEmiSource:
    return _cards


def alerts() -> AlertPublisher:
    return _alerts


def install(
    *,
    gold: GoldValuation | None = None,
    cards: CardEmiSource | None = None,
    alerts: AlertPublisher | None = None,
) -> None:
    global _gold, _cards, _alerts
    _gold = gold or _gold
    _cards = cards or _cards
    _alerts = alerts or _alerts


def reset() -> None:
    """Back to the null adapters (tests only)."""
    global _gold, _cards, _alerts
    _gold, _cards, _alerts = NullGoldValuation(), NullCardEmiSource(), EventAlertPublisher()


__all__ = ["loan_events"]
