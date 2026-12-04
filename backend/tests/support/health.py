"""Fixtures shared by the health tests: fake ports bound for a test, and a GET helper."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.health.application import ports as p
from tests.unit.health.fakes import ports_for, scenario


@pytest.fixture
def facts(db: None) -> Iterator[Callable[..., dict[str, Any]]]:
    """Bind a synthetic scenario behind the ports; returns the (mutable) scenario data."""

    def bind(name: str = "spec-worked-example", **changes: Any) -> dict[str, Any]:
        data = scenario(name, **changes)
        p.bind(ports_for(data))
        return data

    yield bind
    p.bind(None)


@pytest.fixture
def api(owner_client: APIClient) -> Callable[..., Any]:
    def get(path: str, **params: Any) -> Any:
        return owner_client.get(f"/api/v1/health-score{path}", params)

    return get
