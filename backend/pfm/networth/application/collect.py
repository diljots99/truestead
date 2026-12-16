"""Ask every registered contributor for items, once per request (research R2, R18).

Contributors are called one after another on one connection. A contributor that fails does not
become a silent zero: it becomes a visible Unknown item and the module is named as unavailable.
"""

from __future__ import annotations

import datetime as dt
import logging
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field

from pfm.common import memo, registry
from pfm.common.networth_contract import (
    FactStatus,
    Kind,
    Side,
    SourceRef,
    UnknownReason,
    ValuedItem,
)
from pfm.networth.domain.balance_sheet import LINE_OF_KIND

log = logging.getLogger(__name__)


@dataclass
class Collected:
    items: dict[dt.date, list[ValuedItem]]
    unavailable: list[str] = field(default_factory=list)
    covered: set[Kind] = field(default_factory=set)

    def at(self, day: dt.date) -> list[ValuedItem]:
        return self.items.get(day, [])


def _unavailable_item(module: str) -> ValuedItem:
    return ValuedItem(
        item_id=uuid.uuid5(uuid.NAMESPACE_URL, f"unavailable:{module}"),
        source=SourceRef(module, "source", module),
        side=Side.ASSET,
        kind=Kind.OTHER_ASSET,
        label=f"{module.capitalize()} (couldn't be read)",
        value_inr=None,
        unknown_reason=UnknownReason.SOURCE_UNAVAILABLE,
        fact_status=FactStatus.UNKNOWN,
    )


def collect(
    dates: Sequence[dt.date], scope_people: Sequence[uuid.UUID] | None, acting: uuid.UUID | None
) -> Collected:
    """Inside `memo.read_scope()` the same question asks the contributors only once."""
    key = ("networth-collect", tuple(dates), acting)
    return memo.cached(key, lambda: _collect(dates, scope_people, acting))


def _collect(
    dates: Sequence[dt.date], scope_people: Sequence[uuid.UUID] | None, acting: uuid.UUID | None
) -> Collected:
    result = Collected({d: [] for d in dates})
    for contributor in registry.contributors():
        try:
            by_date = contributor.positions(list(dates), scope_people, acting)
            result.covered |= set(contributor.coverage().kinds)
        except Exception:
            log.warning("networth contributor %s failed", contributor.module, exc_info=True)
            result.unavailable.append(contributor.module)
            for d in dates:
                result.items[d].append(_unavailable_item(contributor.module))
            continue
        for d in dates:
            result.items[d].extend(by_date.get(d, []))
    return result


def not_yet_tracked(covered: set[Kind]) -> list[str]:
    """Record kinds nobody reports yet, by balance-sheet line label (FR-009)."""
    seen: dict[str, None] = {}
    for kind, row in LINE_OF_KIND.items():
        if kind not in covered:
            seen[row[3]] = None
    return list(seen)
