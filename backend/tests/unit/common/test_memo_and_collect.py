"""The bulk-operation helpers: the lookup memo and held-back (collected) events."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pytest

from pfm.common import events, memo


@dataclass(frozen=True)
class Ping:
    n: int


@dataclass(frozen=True)
class Pong:
    n: int


@pytest.fixture(autouse=True)
def _isolated() -> Any:
    saved = {k: list(v) for k, v in events._handlers.items()}
    saved_batch = dict(events._batch_handlers)
    events._handlers.clear()
    yield
    events._handlers.clear()
    events._handlers.update(saved)
    events._batch_handlers.clear()
    events._batch_handlers.update(saved_batch)


def test_remember_computes_every_time_outside_a_scope() -> None:
    calls: list[int] = []
    assert memo.remember("k", lambda: calls.append(1) or len(calls)) == 1
    assert memo.remember("k", lambda: calls.append(1) or len(calls)) == 2


def test_remember_computes_once_per_key_inside_a_scope_and_nested_scopes_join() -> None:
    calls: list[str] = []

    def get(key: str) -> int:
        return memo.remember(key, lambda: calls.append(key) or len(calls))

    with memo.scope():
        assert get("a") == get("a") == 1
        with memo.scope():  # joins the outer scope: "a" is still remembered
            assert get("a") == 1
            assert get("b") == 2
    assert calls == ["a", "b"]
    assert get("a") == 3  # the scope is gone


def test_collect_holds_events_then_batches_or_loops() -> None:
    seen: list[Any] = []
    events.register(Ping, lambda e: seen.append(("one", e.n)))
    events.register(
        Ping, lambda e: seen.append(("unused", e.n)), batch=lambda b: seen.append(("many", len(b)))
    )
    with events.collect(Ping):
        events.publish(Ping(1))
        events.publish(Ping(2))
        assert seen == []  # held back
    assert seen == [("one", 1), ("one", 2), ("many", 2)]


def test_collect_ignores_other_event_types_and_empty_blocks() -> None:
    seen: list[Any] = []
    events.register(Pong, lambda e: seen.append(e.n))
    events.register(Ping, lambda e: seen.append(e.n))
    with events.collect(Ping):
        events.publish(Pong(7))  # not collected: delivered at once
        assert seen == [7]
    assert seen == [7]  # nothing was held, so nothing flushed


def test_collect_drops_events_when_the_block_fails_and_nests() -> None:
    seen: list[int] = []
    events.register(Ping, lambda e: seen.append(e.n))
    with pytest.raises(RuntimeError), events.collect(Ping):
        events.publish(Ping(1))
        raise RuntimeError
    assert seen == []
    with events.collect(Ping):
        with events.collect(Ping):  # joins the outer block
            events.publish(Ping(2))
        assert seen == []
        with events.collect(Ping, Pong):  # Pong is new, Ping already held
            events.publish(Ping(3))
    assert seen == [2, 3]


def test_clear_forgets_batch_handlers_too() -> None:
    events.register(Ping, lambda e: None, batch=lambda b: None)
    events.clear()
    assert not events._handlers and not events._batch_handlers
