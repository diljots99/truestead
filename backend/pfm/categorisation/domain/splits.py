"""Split rule parts: fixed amounts or percentages summing to the line total (research R9)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from pfm.common.allocation import allocate
from pfm.common.money import Money


class InvalidSplit(ValueError):
    pass


def validate_parts(parts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if len(parts) < 2:
        raise InvalidSplit("A split needs at least two parts.")
    kinds = {("amount" in p, "percent" in p) for p in parts}
    if len(kinds) != 1 or kinds == {(True, True)} or kinds == {(False, False)}:
        raise InvalidSplit("Give every part an amount, or every part a percentage.")
    if "percent" in parts[0] and sum(Decimal(str(p["percent"])) for p in parts) != 100:
        raise InvalidSplit("Percentages must add up to 100.")
    return parts


def apply(
    parts: list[dict[str, Any]], total: Decimal, currency: str = "INR"
) -> list[dict[str, Any]]:
    """Resolve parts to amounts that sum to `total` (largest remainder for percentages)."""
    validate_parts(parts)
    if "amount" in parts[0]:
        amounts = [Decimal(str(p["amount"])) for p in parts]
        if sum(amounts) != total:
            raise InvalidSplit("The parts must add up to the line total.")
    else:
        amounts = [
            m.amount
            for m in allocate(
                Money(total, currency), [Decimal(str(p["percent"])) for p in parts]
            ).parts
        ]
    return [
        {"category_id": p["category_id"], "amount": str(a)}
        for p, a in zip(parts, amounts, strict=True)
    ]
