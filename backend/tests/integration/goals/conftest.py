from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest

from tests.fakes.goals_ports import Fakes, bound


@pytest.fixture
def fakes(household: Any) -> Iterator[Fakes]:
    with bound() as f:
        yield f
