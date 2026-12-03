"""Fixtures for notification tests."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from pfm.common import clock as clock_module
from pfm.common.clock import FixedClock
from pfm.identity.application.membership import actor_for
from tests.fakes.providers import FakeProvider, providers
from tests.integration.accounts.conftest import folks  # noqa: F401
from tests.integration.obligations.conftest import call  # noqa: F401


@pytest.fixture
def member_id(household: Any) -> Any:
    return actor_for(household["owner"].pk).person_id


@pytest.fixture
def fakes() -> Any:
    email, telegram, push = FakeProvider(), FakeProvider(), FakeProvider()
    with providers(email=email, telegram=telegram, web_push=push):
        yield {"email": email, "telegram": telegram, "web_push": push}


def at(day: str, hour: int = 4, minute: int = 0) -> dt.datetime:
    y, m, d = (int(x) for x in day.split("-"))
    return dt.datetime(y, m, d, hour, minute, tzinfo=dt.UTC)


def set_now(when: dt.datetime) -> None:
    clock_module.set_clock(FixedClock(when))
