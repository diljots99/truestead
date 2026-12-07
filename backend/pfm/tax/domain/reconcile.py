"""AIS / 26AS item matching against facts the platform already holds."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from pfm.tax.domain.documents import AisRow
from pfm.tax.domain.types import ZERO, SourceRef

MATCHED = "matched"
DIFFERS = "differs"
MISSING = "missing_in_platform"


@dataclass(frozen=True)
class PlatformFact:
    category: str
    source_name: str
    amount: Decimal
    ref: SourceRef
    label: str = ""


@dataclass(frozen=True)
class ItemResult:
    row: AisRow
    status: str
    platform_amount: Decimal | None
    fact_ref: SourceRef | None
    suggestion: str | None


@dataclass(frozen=True)
class Reconciliation:
    items: tuple[ItemResult, ...]
    platform_only: tuple[PlatformFact, ...]


def _norm(name: str) -> str:
    return " ".join(name.lower().split())


def reconcile(
    rows: tuple[AisRow, ...], facts: tuple[PlatformFact, ...], tolerance: Decimal = Decimal("1")
) -> Reconciliation:
    unused = list(facts)
    results: list[ItemResult] = []
    for row in rows:
        candidates = [f for f in unused if f.category == row.category]
        same_source = [f for f in candidates if _norm(f.source_name) == _norm(row.source_name)]
        exact = next(
            (f for f in same_source if abs(f.amount - row.reported_amount) <= tolerance), None
        )
        if exact is not None:
            unused.remove(exact)
            results.append(ItemResult(row, MATCHED, exact.amount, exact.ref, None))
            continue
        pick = same_source[0] if same_source else None
        if pick is None:
            # A single fact of this category with the same amount from a differently named source.
            pick = next(
                (f for f in candidates if abs(f.amount - row.reported_amount) <= tolerance), None
            )
            if pick is not None:
                unused.remove(pick)
                results.append(ItemResult(row, MATCHED, pick.amount, pick.ref, None))
                continue
        if pick is not None:
            unused.remove(pick)
            results.append(
                ItemResult(
                    row,
                    DIFFERS,
                    pick.amount,
                    pick.ref,
                    f"The platform holds {pick.amount} for this source; "
                    "check the statement or certificate.",
                )
            )
            continue
        results.append(
            ItemResult(
                row,
                MISSING,
                None,
                None,
                f"Nothing recorded for {row.source_name}; look for a missing statement, "
                "certificate or transaction.",
            )
        )
    return Reconciliation(tuple(results), tuple(unused))


def total_difference(rec: Reconciliation) -> Decimal:
    return sum(
        (
            r.row.reported_amount - (r.platform_amount or ZERO)
            for r in rec.items
            if r.status != MATCHED
        ),
        ZERO,
    )
