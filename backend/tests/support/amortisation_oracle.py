"""An independent oracle for the amortisation engine (research R27, SC-003).

A naive month-by-month loop in exact `Fraction` arithmetic. It shares no code with
`pfm.loans.domain.amortisation`: the engine is never checked against itself.
"""

from __future__ import annotations

import calendar
import datetime as dt
import math
from fractions import Fraction


def _round_half_up(value: Fraction) -> Fraction:
    cents = value * 100
    return Fraction(math.floor(cents + Fraction(1, 2)), 100)


def _round_up(value: Fraction) -> Fraction:
    return Fraction(math.ceil(value * 100), 100)


def _month(start: dt.date, n: int, day: int) -> dt.date:
    index = start.year * 12 + start.month - 1 + n
    year, month = divmod(index, 12)
    month += 1
    return dt.date(year, month, min(day, calendar.monthrange(year, month)[1]))


def oracle_schedule(
    principal: str,
    annual_rate: str,
    months: int,
    start: dt.date,
    emi_day: int,
    *,
    daily: bool = False,
    up: bool = False,
) -> list[tuple[dt.date, Fraction, Fraction, Fraction, Fraction]]:
    """Rows of (due, interest, principal, closing, payment) for a fixed-rate, fixed-tenure loan."""
    p = Fraction(principal)
    rate = Fraction(annual_rate) / 100
    r = rate / 12
    if r == 0:
        raw = p / months
    else:
        growth = (1 + r) ** months
        raw = p * r * growth / (growth - 1)
    emi = _round_up(raw) if up else _round_half_up(raw)
    rows = []
    balance = p
    previous = start
    n = 0
    while balance > 0:
        n += 1
        due = _month(start, n, emi_day)
        if due <= previous:
            n += 1
            due = _month(start, n, emi_day)
        if daily:
            interest = _round_half_up(balance * rate * (due - previous).days / 365)
        else:
            interest = _round_half_up(balance * r)
        if balance + interest <= emi or len(rows) + 1 == months:
            pay, princ = balance + interest, balance
        else:
            pay, princ = emi, emi - interest
        balance -= princ
        rows.append((due, interest, princ, balance, pay))
        previous = due
    return rows
