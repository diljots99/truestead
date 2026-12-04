"""In-memory fakes for the health ports, driven by the synthetic F13 fixtures (T010)."""

from __future__ import annotations

import copy
import datetime as dt
import uuid
from typing import Any

from pfm.health.application import ports as p
from pfm.health.domain.defaults import DEFAULT_BANDS, DEFAULT_WEIGHTS
from pfm.health.domain.types import Settings
from pfm.health.infrastructure import fixture_ports

NOW = dt.datetime(2026, 1, 1, tzinfo=dt.UTC)


def default_settings(**weights: Any) -> Settings:
    from decimal import Decimal

    merged = {**DEFAULT_WEIGHTS}
    for key, value in weights.items():
        from pfm.health.domain.types import Key

        merged[Key(key)] = Decimal(str(value))
    return Settings(1, NOW, "defaults", None, merged, dict(DEFAULT_BANDS))


def query(
    as_of: dt.date = dt.date(2026, 11, 30),
    person: uuid.UUID | None = None,
    basis: str = "responsibility",
) -> p.Query:
    return p.Query(person, basis, as_of, dt.date(2026, 11, 30), True, uuid.uuid4(), 1)


def scenario(name: str = "spec-worked-example", **changes: Any) -> dict[str, Any]:
    data = copy.deepcopy(fixture_ports.load(name))
    data.update(changes)
    return data


def ports_for(data: dict[str, Any]) -> p.Ports:
    return fixture_ports.fixture_ports(data)
