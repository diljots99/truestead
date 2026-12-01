"""T009: the synchronous event dispatcher."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

import pytest

from pfm.common import events


@dataclass(frozen=True)
class Ping:
    tenant_id: uuid.UUID


@dataclass(frozen=True)
class Other:
    pass


@pytest.fixture(autouse=True)
def _isolated_handlers() -> None:
    events.clear(Ping)
    events.clear(Other)
    yield  # type: ignore[misc]
    events.clear(Ping)
    events.clear(Other)


def test_handlers_run_in_registration_order() -> None:
    seen: list[str] = []
    events.register(Ping, lambda e: seen.append("first"))
    events.register(Ping, lambda e: seen.append("second"))
    events.publish(Ping(uuid.uuid4()))
    assert seen == ["first", "second"]


def test_a_handler_sees_the_event_and_only_its_own_type_is_delivered() -> None:
    got: list[object] = []
    events.register(Ping, got.append)
    tenant = uuid.uuid4()
    events.publish(Ping(tenant))
    events.publish(Other())
    assert got == [Ping(tenant)]


def test_a_handler_exception_reaches_the_publisher_and_stops_later_handlers() -> None:
    later: list[str] = []

    def boom(event: object) -> None:
        raise RuntimeError("flagging failed")

    events.register(Ping, boom)
    events.register(Ping, lambda e: later.append("ran"))
    with pytest.raises(RuntimeError, match="flagging failed"):
        events.publish(Ping(uuid.uuid4()))
    assert later == []


def test_publishing_with_no_handlers_is_fine() -> None:
    events.publish(Other())


def test_there_is_no_global_tenant_state() -> None:
    """Two tenants' events are handled independently: the handler only sees what is passed in."""
    seen: list[uuid.UUID] = []
    events.register(Ping, lambda e: seen.append(e.tenant_id))
    a, b = uuid.uuid4(), uuid.uuid4()
    events.publish(Ping(a))
    events.publish(Ping(b))
    assert seen == [a, b]


def test_clear_removes_handlers() -> None:
    seen: list[int] = []
    events.register(Ping, lambda e: seen.append(1))
    events.clear()
    events.publish(Ping(uuid.uuid4()))
    assert seen == []
