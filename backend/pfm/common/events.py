"""Synchronous, in-transaction domain events (research R2).

A module publishes an event inside its own transaction; handlers registered by other modules'
composition roots (their `apps.py`) run immediately, in registration order. A handler that raises
aborts the publisher's transaction, so a reaction such as "flag the statement broken" cannot be
lost. Events carry what they need (including the tenant id): there is no global tenant state here.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from typing import Any

Handler = Callable[[Any], None]
_handlers: dict[type, list[Handler]] = defaultdict(list)


def register(event_type: type, handler: Handler) -> None:
    """Run `handler` whenever an event of `event_type` is published. Order is registration order."""
    _handlers[event_type].append(handler)


def publish(event: object) -> None:
    """Call every handler for the event's type now. A handler's exception reaches the caller."""
    for handler in list(_handlers[type(event)]):
        handler(event)


def clear(event_type: type | None = None) -> None:
    """Forget handlers (tests only)."""
    if event_type is None:
        _handlers.clear()
    else:
        _handlers.pop(event_type, None)
