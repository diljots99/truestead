"""Foreign holdings and accounts listing, and the foreign-income flag. No tax is computed."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from pfm.tax.domain.rules.model import RuleSet


@dataclass(frozen=True)
class ForeignHolding:
    label: str
    country: str
    value: Decimal
    currency: str
    dates: Mapping[str, str]


def listing(holdings: tuple[ForeignHolding, ...], rules: RuleSet) -> list[dict[str, str]]:
    """One row per holding with exactly the fields and dates the rule set's block asks for."""
    rows = []
    for h in holdings:
        row = {"holding": h.label, "country": h.country, "value": f"{h.value} {h.currency}"}
        row = {k: v for k, v in row.items() if k in rules.foreign_fields}
        for name in rules.foreign_dates:
            row[name] = h.dates.get(name, "")
        rows.append(row)
    return rows


def income_flag(holdings: tuple[ForeignHolding, ...], foreign_income: bool) -> str | None:
    if holdings or foreign_income:
        return (
            "You hold assets or earn income outside India. Reporting rules apply; "
            "this planner lists them but does not compute tax on them. "
            "Check with your chartered accountant."
        )
    return None
