"""Actuals adapter for back-testing: the real balance of the same accounts on a due date."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from pfm.accounts.application import obligation_port, report_port
from pfm.forecast.application.ports import ActualEntry
from pfm.ledger.application import accounts_port


class Actuals:
    def total_balance(self, account_ids: list[str], day: dt.date) -> Decimal | None:
        total = Decimal(0)
        for fid in account_ids:
            info = obligation_port.balance_as_of(_uuid(fid), day)
            if info.balance is None:
                return None
            total += info.balance
        return total

    def closed(self, account_ids: list[str], day: dt.date) -> list[str]:
        existing = {str(c.financial_account_id) for c in report_port.classify().values()}
        return [a for a in account_ids if a not in existing]

    def entries(self, account_ids: list[str], start: dt.date, end: dt.date) -> list[ActualEntry]:
        by_financial = {c.financial_account_id: c for c in report_port.classify().values()}
        out: list[ActualEntry] = []
        for fid in account_ids:
            classified = by_financial.get(_uuid(fid))
            if classified is None:
                continue
            for line in accounts_port.lines_in_range(classified.ledger_account_id, start, end):
                out.append(
                    ActualEntry(
                        fid,
                        line.entry_date,
                        "in" if line.side == "D" else "out",
                        line.amount.amount,
                        line.description or "Entry",
                    )
                )
        return out


def _uuid(value: str) -> uuid.UUID:
    return uuid.UUID(value)
