"""Bill totals check and masking (data-model.md Bill rule, Principle II).

When the bill carries components they must add up to the amount due; if not, the bill waits in
review and no amount is guessed.
"""

from __future__ import annotations

from decimal import Decimal


def components_total(
    previous_balance: Decimal | None,
    current_charges: Decimal | None,
    taxes: Decimal | None,
    rebates: Decimal | None,
    late_fees: Decimal | None,
) -> Decimal | None:
    """previous + current + taxes + late fees - rebates, or None when no component is present."""
    parts = (previous_balance, current_charges, taxes, rebates, late_fees)
    if all(p is None for p in parts):
        return None
    zero = Decimal(0)
    return (
        (previous_balance or zero)
        + (current_charges or zero)
        + (taxes or zero)
        + (late_fees or zero)
        - (rebates or zero)
    )


def reconciles(amount_due: Decimal, total: Decimal | None) -> bool:
    return total is None or total == amount_due


def bill_status(amount_due: Decimal, total: Decimal | None, trusted: bool) -> str:
    """`needs_review` when the parts do not add up; `read` for a reader's result; else confirmed."""
    if not reconciles(amount_due, total):
        return "needs_review"
    return "read" if trusted else "confirmed"


def mask_number(number: str) -> str:
    """Show only the last four characters of a consumer or reference number."""
    clean = "".join(number.split())
    return "*" * max(len(clean) - 4, 3) + clean[-4:] if len(clean) > 4 else "*" * len(clean)
