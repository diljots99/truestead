"""The goals port fakes live in the app so the fixture command can use them too."""

from pfm.goals.infrastructure.fixture_ports import Fakes, bound

__all__ = ["Fakes", "bound"]
