from __future__ import annotations

from collections.abc import Iterator

import pytest

from pfm.common import registry


@pytest.fixture
def empty_registry() -> Iterator[None]:
    """A blank registry for the test; the real registrations come back afterwards."""
    saved = (dict(registry._contributors), dict(registry._sources))
    registry.clear()
    yield
    registry.clear()
    registry._contributors.update(saved[0])
    registry._sources.update(saved[1])
