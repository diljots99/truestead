"""What changed net worth between two dates; the parts always sum to the change (US6, R13)."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal


@dataclass(frozen=True)
class ChangeExplanation:
    period_start: dt.date
    period_end: dt.date
    opening_net_worth: Decimal
    closing_net_worth: Decimal
    change: Decimal
    net_savings: Decimal
    investment_value_change: Decimal
    other_changes: list[tuple[str, Decimal]] = field(default_factory=list)
    investment_flows_known: bool = True

    @property
    def check(self) -> Decimal:
        """Always zero: the last "other" entry is the exact remainder."""
        return self.change - (
            self.net_savings
            + self.investment_value_change
            + sum((a for _, a in self.other_changes), Decimal(0))
        )


def explain(
    period_start: dt.date,
    period_end: dt.date,
    opening: Decimal,
    closing: Decimal,
    net_savings: Decimal,
    investment_value_change: Decimal,
    causes: list[tuple[str, Decimal]],
    investment_flows_known: bool = True,
) -> ChangeExplanation:
    """`causes` are itemised known effects; the remainder is appended as `not_explained`."""
    change = closing - opening
    remainder = (
        change - net_savings - investment_value_change - sum((a for _, a in causes), Decimal(0))
    )
    return ChangeExplanation(
        period_start,
        period_end,
        opening,
        closing,
        change,
        net_savings,
        investment_value_change,
        [*causes, ("not_explained", remainder)],
        investment_flows_known,
    )
