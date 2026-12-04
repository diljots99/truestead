"""Net worth adapter (F07): current net worth and actual savings to date for the financial year."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from pfm.forecast.domain import calendar
from pfm.identity.application.membership import owner_actor
from pfm.networth.application import balance_sheet, cash_flow, context


class Worth:
    available = True

    def _context(self, as_of: dt.date) -> context.ViewContext | None:
        actor = owner_actor()
        if actor is None:
            return None
        return context.build_context(actor, None, "responsibility", as_of)

    def net_worth(self, as_of: dt.date) -> Decimal | None:
        ctx = self._context(as_of)
        if ctx is None:
            return None
        return Decimal(balance_sheet.balance_sheet(ctx)["net_worth"]["amount"])

    def savings_ytd(self, as_of: dt.date) -> Decimal | None:
        ctx = self._context(as_of)
        if ctx is None:
            return None
        return cash_flow.range_savings(ctx, calendar.fy_start(as_of), as_of)[0]

    def loan_outstanding(self, on: dt.date) -> Decimal | None:
        return None  # F05 `outstanding_projection` is not exposed yet (T131)
