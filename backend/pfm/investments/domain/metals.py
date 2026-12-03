"""Gold and silver: metal-content value, purity and pledge guard (FR-016, FR-022, FR-023)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

PURITY_FACTORS = {
    "24K": Decimal(24) / Decimal(24),
    "22K": Decimal(22) / Decimal(24),
    "18K": Decimal(18) / Decimal(24),
    "14K": Decimal(14) / Decimal(24),
    "999": Decimal("0.999"),
    "925": Decimal("0.925"),
}


class PledgeError(ValueError):
    code = "item_pledged"


@dataclass(frozen=True)
class MetalValue:
    amount: Decimal | None
    note: str
    from_factor: bool = False


def metal_value(
    weight_grams: Decimal,
    purity: str,
    rates: dict[str, Decimal],
    purity_per_mille: int | None = None,
) -> MetalValue:
    """weight x rate per gram of the matching purity. A missing rate for that purity falls back to
    the 24K rate times the purity factor and says so. Unknown purity gives Unknown."""
    if purity == "unknown":
        return MetalValue(None, "Purity is not known, so the value is Unknown.")
    if purity == "other":
        base = rates.get("24K") or rates.get("999")
        if not purity_per_mille or base is None:
            return MetalValue(None, "Purity or rate missing, so the value is Unknown.")
        return MetalValue(
            weight_grams * base * Decimal(purity_per_mille) / Decimal(1000),
            "From the pure-metal rate times the stated purity.",
            True,
        )
    if purity in rates:
        return MetalValue(weight_grams * rates[purity], "From the published rate for this purity.")
    pure = rates.get("24K") if purity.endswith("K") else rates.get("999")
    factor = PURITY_FACTORS.get(purity)
    if pure is None or factor is None:
        return MetalValue(None, "No rate is available, so the value is Unknown.")
    return MetalValue(
        weight_grams * pure * factor, f"From the pure-metal rate times the {purity} factor.", True
    )


def guard_sale(pledged: bool) -> None:
    if pledged:
        raise PledgeError("This item is pledged to a loan. Release the pledge before selling it.")


def cost_known(cost: Decimal | None) -> bool:
    return cost is not None
