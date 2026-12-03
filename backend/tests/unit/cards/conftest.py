"""Shared builders for the cards unit tests (T004)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from pfm.cards.domain.bill_status import Bill, Payment
from pfm.cards.domain.summary import Figures


def D(value: str) -> Decimal:
    return Decimal(value)


def bill(
    total: str = "23460.00",
    minimum: str = "1180.00",
    statement: dt.date = dt.date(2026, 11, 18),
    due: dt.date = dt.date(2026, 12, 7),
) -> Bill:
    return Bill(uuid.uuid4(), statement, due, D(total), D(minimum))


def payment(amount: str, day: dt.date, confirmed: bool = True) -> Payment:
    return Payment(uuid.uuid4(), day, D(amount), confirmed)


def figures(total_due: str | None = None, **changes: str) -> Figures:
    base = {
        "opening": "10000.00",
        "purchases": "15000.00",
        "emis_billed": "2000.00",
        "interest": "300.00",
        "fees": "100.00",
        "taxes": "60.00",
        "payments_credits": "4000.00",
    }
    base.update(changes)
    v = {k: Decimal(x) for k, x in base.items()}
    total = (
        v["opening"]
        + v["purchases"]
        + v["emis_billed"]
        + v["interest"]
        + v["fees"]
        + v["taxes"]
        - v["payments_credits"]
    )
    return Figures(total_due=Decimal(total_due) if total_due else total, **v)
