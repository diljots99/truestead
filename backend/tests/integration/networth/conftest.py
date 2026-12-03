"""Fixtures for net-worth integration tests: accounts fixtures, fake sources, a small household."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.common import registry
from tests.integration.accounts.conftest import folks, inr, pair, register  # noqa: F401
from tests.support.networth import post_entry  # noqa: F401


@pytest.fixture
def sources() -> Iterator[Any]:
    """Register fake sources for a test; the real registrations come back afterwards."""
    saved = dict(registry._sources)

    def add(name: str, source: Any) -> None:
        registry._sources.pop(name, None)
        registry.register_source(name, source)

    yield add
    registry._sources.clear()
    registry._sources.update(saved)


@pytest.fixture
def api(owner_client: APIClient) -> Any:
    def get(path: str, **params: Any) -> Any:
        return owner_client.get(f"/api/v1/dashboard{path}", params)

    return get
