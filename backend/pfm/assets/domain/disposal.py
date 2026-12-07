"""Disposal arithmetic: the ledger result against cost (a fact) and the gain against carried
value (an estimate), kept apart (OQ1 provisional design)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

TYPES = ("sold", "gifted", "written_off", "returned", "replaced")


@dataclass(frozen=True)
class DisposalFigures:
    proceeds: Decimal
    cost: Decimal
    ledger_result: Decimal  # proceeds - cost: what the ledger records
    carried_value: Decimal | None
    gain_loss: Decimal | None  # proceeds - carried value; None when the value was unknown


def figures(proceeds: Decimal, cost: Decimal, carried_value: Decimal | None) -> DisposalFigures:
    return DisposalFigures(
        proceeds=proceeds,
        cost=cost,
        ledger_result=proceeds - cost,
        carried_value=carried_value,
        gain_loss=None if carried_value is None else proceeds - carried_value,
    )


def labels(f: DisposalFigures) -> dict[str, str]:
    return {
        "ledger_result": "Result against cost (recorded in your books)",
        "gain_loss": (
            "Gain or loss against carried value (estimate)"
            if f.gain_loss is not None
            else "Gain or loss unknown: no value was known"
        ),
    }
