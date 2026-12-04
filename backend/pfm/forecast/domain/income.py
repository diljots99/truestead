"""Late income and its 7-day sensitivity (research R7). Irregular income is never assumed."""

from __future__ import annotations

import dataclasses
import datetime as dt
from decimal import Decimal
from typing import Any

from pfm.forecast.domain import scenarios
from pfm.forecast.domain.model import ZERO, Parameters, Result, Snapshot


def late_income(result: Result) -> list[Any]:
    return [i for i in result.items if i.status == "late" and i.direction == "in"]


def delayed_snapshot(snapshot: Snapshot, parameters: Parameters) -> Snapshot | None:
    """The same snapshot with every late income arriving `late_income_sensitivity_days` from today."""  # noqa: E501
    arrival = snapshot.as_of + dt.timedelta(days=parameters.late_income_sensitivity_days)
    changed = False
    items = []
    for item in snapshot.items:
        late = (
            item.direction == "in"
            and not item.fulfilled
            and item.amount is not None
            and item.date < snapshot.as_of
        )
        if late:
            changed = True
            items.append(dataclasses.replace(item, date=arrival))
        else:
            items.append(item)
    return dataclasses.replace(snapshot, items=tuple(items)) if changed else None


def sensitivity(base: Result, delayed: Result) -> dict[str, Any]:
    """Balance differences at the horizons and any flags the delay would add."""
    diff = scenarios.compare(base, delayed)
    worst = ZERO
    for row in diff["days"]:  # type: ignore[attr-defined]
        worst = min(worst, row["difference"])
    return {
        "late_items": [i.label for i in late_income(base)],
        "horizons": diff["horizons"],
        "new_flags": diff["new_flags"],
        "largest_dip": worst if isinstance(worst, Decimal) else ZERO,
    }
