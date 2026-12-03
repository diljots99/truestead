"""Connector permission names a household owner can give an assistant (Q9).

Each feature adds its own names here; the connector grant screen lists them. F05 adds two:
reading the uncategorised queue, and proposing (never creating) categorisation rules.
"""

from __future__ import annotations

CATEGORISATION_SCOPES = ("categorisation.queue.read", "categorisation.propose")
