"""Scenario overlays (research R10): a new snapshot from base plus changes; base is untouched."""

from __future__ import annotations

import dataclasses
import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from pfm.forecast.domain.model import ExpectedItem, Flag, Horizon, Result, Snapshot

KINDS = ("pause_source", "change_amount", "shift_date", "change_income")


@dataclass(frozen=True)
class Override:
    id: str
    kind: str
    source_ref: str
    from_date: dt.date
    to_date: dt.date | None = None
    new_amount: Decimal | None = None
    shift_days: int | None = None


def _covers(override: Override, item: ExpectedItem) -> bool:
    return (
        item.source_ref == override.source_ref
        and item.date >= override.from_date
        and (override.to_date is None or item.date <= override.to_date)
    )


def _rescale(item: ExpectedItem, new_amount: Decimal) -> ExpectedItem:
    ratio = Decimal(0) if not item.amount else new_amount / item.amount
    return dataclasses.replace(
        item,
        amount=new_amount,
        low=new_amount,
        high=new_amount,
        expense_amount=item.expense_amount * ratio,
        income_amount=item.income_amount * ratio,
    )


def apply_overlay(
    base: Snapshot, added: Sequence[ExpectedItem], overrides: Sequence[Override]
) -> tuple[Snapshot, tuple[str, ...]]:
    """(new snapshot, ids of overrides whose source no longer exists)."""
    items = list(base.items)
    missing = []
    for override in overrides:
        if not any(i.source_ref == override.source_ref for i in base.items):
            missing.append(override.id)
            continue
        out: list[ExpectedItem] = []
        for item in items:
            if not _covers(override, item):
                out.append(item)
            elif override.kind == "pause_source":
                continue
            elif override.kind == "shift_date":
                out.append(
                    dataclasses.replace(
                        item, date=item.date + dt.timedelta(days=override.shift_days or 0)
                    )
                )
            else:
                assert override.new_amount is not None  # the API requires it for amount changes
                out.append(_rescale(item, override.new_amount))
        items = out
    return dataclasses.replace(base, items=tuple([*items, *added])), tuple(missing)


def _key(flag: Flag) -> tuple[str, str, dt.date]:
    return (flag.account_id, flag.kind, flag.first_breach_date)


def compare(base: Result, scenario: Result) -> dict[str, object]:
    """Differences by horizon and by day (household total) plus new and cleared flags."""
    scen_h = {h.key: h for h in scenario.headline}
    horizons = [
        {
            "key": h.key,
            "day": h.day,
            "base": h.expected,
            "scenario": scen_h[h.key].expected,
            "difference": scen_h[h.key].expected - h.expected,
        }
        for h in base.headline
        if h.key in scen_h
    ]
    scen_days = {r.day: r for r in scenario.balances if r.series == "total_responsibility"}
    days = [
        {
            "day": r.day,
            "base": r.expected,
            "scenario": scen_days[r.day].expected,
            "difference": scen_days[r.day].expected - r.expected,
        }
        for r in base.balances
        if r.series == "total_responsibility"
        and r.day in scen_days
        and scen_days[r.day].expected != r.expected
    ]
    base_keys = {_key(f) for f in base.flags}
    scen_keys = {_key(f) for f in scenario.flags}
    return {
        "horizons": horizons,
        "days": days,
        "new_flags": [f for f in scenario.flags if _key(f) not in base_keys],
        "cleared_flags": [f for f in base.flags if _key(f) not in scen_keys],
    }


def horizon_map(result: Result) -> dict[str, Horizon]:
    return {h.key: h for h in result.headline}
