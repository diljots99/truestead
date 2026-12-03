"""Where the savings went, and what the leftover difference comes from (US5 scenario 6).

Known parts are subtracted; whatever remains is shown as its own `difference` and itemised causes,
never folded into another line. The part no cause explains is `not_explained` (Q4)."""

from __future__ import annotations

from decimal import Decimal

from pfm.networth.domain.cash_flow import SavingsUse


def where_it_went(
    net_savings: Decimal,
    net_invested: Decimal | None,
    loan_principal_repaid: Decimal | None,
    change_in_cash: Decimal | None,
    causes: list[tuple[str, Decimal]],
) -> SavingsUse:
    known = sum(
        (x for x in (net_invested, loan_principal_repaid, change_in_cash) if x is not None),
        Decimal(0),
    )
    difference = net_savings - known
    explained = sum((amount for _, amount in causes), Decimal(0))
    return SavingsUse(
        net_invested=net_invested,
        loan_principal_repaid=loan_principal_repaid,
        change_in_cash=change_in_cash,
        difference=difference,
        difference_causes=list(causes),
        not_explained=difference - explained,
    )
