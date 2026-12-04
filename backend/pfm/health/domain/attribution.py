"""Change attribution that sums exactly (research R6, SC-004).

The parts are whole numbers that add up to the difference of the two displayed scores. This is a
largest-remainder split like `pfm.common.allocation`, but over signed integers: that allocator
splits a non-negative money amount, so it cannot carry a fall in one part and a rise in another."""

from __future__ import annotations

import math
from collections.abc import Mapping
from decimal import Decimal


def split_change[K: str](deltas: Mapping[K, Decimal], change: int) -> dict[K, int]:
    """Whole-number parts of `change` that follow the unrounded `deltas` as closely as possible."""
    floors = {k: math.floor(v) for k, v in deltas.items()}
    remainder = change - sum(floors.values())
    order = sorted(deltas, key=lambda k: (-(deltas[k] - floors[k]), k))
    parts = dict(floors)
    for k in order[:remainder]:
        parts[k] += 1
    return parts
