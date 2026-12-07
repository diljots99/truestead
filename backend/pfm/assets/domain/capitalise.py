"""Capitalisation rules: how much of a purchase line is still free to move, and the
cost-component sum rule (data-model.md AssetPurchaseLink, AssetCostComponent). Decimal only."""

from __future__ import annotations

from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal

ZERO = Decimal(0)
PENNY = Decimal("0.01")
COMPONENT_KINDS = (
    "item_price",
    "tax",
    "delivery",
    "installation",
    "stamp_duty",
    "registration",
    "other",
)


class CapitaliseError(ValueError):
    code = "invalid_capitalisation"

    def __init__(self, message: str, code: str | None = None) -> None:
        super().__init__(message)
        if code:  # pragma: no branch
            self.code = code


def money(value: Decimal) -> Decimal:
    return value.quantize(PENNY, rounding=ROUND_HALF_UP)


def capitalisable_remaining(line_amount: Decimal, linked: Iterable[Decimal]) -> Decimal:
    """What is left of a line after earlier capitalisations; never below zero."""
    return max(ZERO, Decimal(line_amount) - sum((Decimal(x) for x in linked), start=ZERO))


def check_amount(amount: Decimal, remaining: Decimal) -> Decimal:
    """A partial amount must be above zero and within what remains (FR-002)."""
    if amount <= 0:
        raise CapitaliseError("The amount to move must be above zero.", "invalid_amount")
    if amount > remaining:
        raise CapitaliseError(
            f"Only {remaining:.2f} of this purchase is still free to move.", "exceeds_remaining"
        )
    return amount


def check_components(components: Iterable[tuple[str, Decimal]], cost: Decimal) -> None:
    """Components break the recorded cost down; they must add up to it exactly (R4)."""
    rows = list(components)
    if not rows:
        return
    for kind, amount in rows:
        if kind not in COMPONENT_KINDS:
            raise CapitaliseError(f"'{kind}' isn't a cost part.", "invalid_component")
        if amount <= 0:
            raise CapitaliseError("Each cost part must be above zero.", "invalid_component")
    total = sum((a for _, a in rows), start=ZERO)
    if total != cost:
        raise CapitaliseError(
            f"The cost parts add up to {total:.2f} but the cost is {cost:.2f}.",
            "components_mismatch",
        )


def cost_of(links: Iterable[tuple[str, Decimal]]) -> Decimal:
    """Recorded cost: postings that put cost in, less reversals (data-model.md)."""
    total = ZERO
    for kind, amount in links:
        total += -Decimal(amount) if kind == "reversal" else Decimal(amount)
    return total
