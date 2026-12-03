"""Combining: one message per channel per member per scheduled time (FR-014)."""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class Due:
    alert_id: uuid.UUID
    member_id: uuid.UUID
    alert_type: str
    scheduled_for: dt.datetime


def combine(alerts: Iterable[Due]) -> dict[tuple[uuid.UUID, dt.datetime], list[Due]]:
    """Group due alerts by (member, scheduled time); each group becomes one message per channel."""
    groups: dict[tuple[uuid.UUID, dt.datetime], list[Due]] = {}
    for alert in alerts:
        groups.setdefault((alert.member_id, alert.scheduled_for), []).append(alert)
    return groups
