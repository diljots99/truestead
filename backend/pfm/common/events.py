"""Synchronous, in-transaction domain events (research R2).

A module publishes an event inside its own transaction; handlers registered by other modules'
composition roots (their `apps.py`) run immediately, in registration order. A handler that raises
aborts the publisher's transaction, so a reaction such as "flag the statement broken" cannot be
lost. Events carry what they need (including the tenant id): there is no global tenant state here.
"""

from __future__ import annotations

import contextvars
from collections import defaultdict
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

Handler = Callable[[Any], None]
BatchHandler = Callable[[list[Any]], None]
_handlers: dict[type, list[Handler]] = defaultdict(list)
_batch_handlers: dict[Handler, BatchHandler] = {}
_collecting: contextvars.ContextVar[dict[type, list[Any]] | None] = contextvars.ContextVar(
    "collecting_events", default=None
)


def register(event_type: type, handler: Handler, *, batch: BatchHandler | None = None) -> None:
    """Run `handler` whenever an event of `event_type` is published. Order is registration order.

    `batch` is optional: a version of the handler that takes every event of one bulk operation at
    once (see `collect`). It must leave the same state as calling `handler` on each event in turn.
    """
    _handlers[event_type].append(handler)
    if batch is not None:
        _batch_handlers[handler] = batch


def publish(event: object) -> None:
    """Call every handler for the event's type now. A handler's exception reaches the caller.

    Inside `collect(event_type)` the event is held back for the flush at the end of the block."""
    held = _collecting.get()
    if held is not None and type(event) in held:
        held[type(event)].append(event)
        return
    for handler in list(_handlers[type(event)]):
        handler(event)


@contextmanager
def collect(*event_types: type) -> Iterator[None]:
    """Hold back events of these types, then hand them to the handlers together at the end.

    For a bulk operation (posting a whole statement) that would publish one event per row: a
    handler that registered a `batch` version gets one call with all the events, any other handler
    is called once per event, in order. All of it runs inside the caller's transaction, so a
    handler that raises still aborts the whole operation. An exception in the block drops the held
    events. A nested `collect` of a type already being collected joins the outer one."""
    outer = _collecting.get()
    mine = [t for t in event_types if outer is None or t not in outer]
    if not mine:
        yield
        return
    held = {**(outer or {}), **{t: [] for t in mine}}
    token = _collecting.set(held)
    try:
        yield
    finally:
        _collecting.reset(token)
    for event_type in mine:
        batch = held[event_type]
        if not batch:
            continue
        for handler in list(_handlers[event_type]):
            if handler in _batch_handlers:
                _batch_handlers[handler](list(batch))
            else:
                for event in batch:
                    handler(event)


def clear(event_type: type | None = None) -> None:
    """Forget handlers (tests only)."""
    if event_type is None:
        _handlers.clear()
        _batch_handlers.clear()
    else:
        _handlers.pop(event_type, None)
