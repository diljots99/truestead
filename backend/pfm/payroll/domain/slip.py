"""Salary slip parsing and the rules that check it (pure Python, no Django).

A slip is read from the lines of text of its PDF. The reader never guesses: a figure it cannot
read, or a slip whose parts do not add up to its own printed totals, is reported in `problems` and
the slip waits for the owner instead of being recorded (Principle III).

The layout handled here is the two-column payroll slip many Indian employers print: earnings on
the left (a monthly rate and the amount for the month), deductions on the right of the same rows,
then "Gross Earnings", "Gross Deductions" and "Net Payable". Identity details on the slip (PAN,
UAN, bank account, name) are deliberately not read.
"""

from __future__ import annotations

import datetime as dt
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

ZERO = Decimal(0)
MONTHS = {
    name: i
    for i, name in enumerate(
        ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"],
        start=1,
    )
}

_CURRENCY = r"(?:₹|Rs\.?|INR)"
_AMOUNT = _CURRENCY + r"\s*(?P<{}>[\d,]+(?:\.\d+)?)"
_MONTH = re.compile(r"Salary Slip for the month of\s+(?P<mon>[A-Za-z]{3})[a-z]*\s+(?P<yy>\d{2,4})")
_HEADER = re.compile(r"^Earnings\b.*\bDeductions\b")
_ROW = re.compile(
    r"^(?P<label>[A-Za-z][A-Za-z .&/-]*?)\s+"
    + _AMOUNT.format("first")
    + r"(?:\s+"
    + _AMOUNT.format("second")
    + r")?(?:\s+(?P<dlabel>[A-Za-z][A-Za-z .&/-]*?)\s+"
    + _AMOUNT.format("damount")
    + r")?$"
)
_GROSS = re.compile(
    r"^Gross Earnings\s+"
    + _AMOUNT.format("monthly")
    + r"\s+"
    + _AMOUNT.format("current")
    + r"\s+Gross Deductions\s+"
    + _AMOUNT.format("deductions")
    + r"$"
)
_NET_ONLY = re.compile(r"^" + _AMOUNT.format("net") + r"$")
_NET_SAME = re.compile(r"^Net Payable\s+" + _AMOUNT.format("net") + r"\b")


@dataclass
class ParsedSlip:
    employer: str = ""
    period: dt.date | None = None
    earnings: dict[str, Decimal] = field(default_factory=dict)
    deductions: dict[str, Decimal] = field(default_factory=dict)
    gross: Decimal | None = None
    total_deductions: Decimal | None = None
    net: Decimal | None = None
    problems: list[str] = field(default_factory=list)


def money(text: str) -> Decimal:
    """`1,23,456.50` -> 123456.50, exact."""
    try:
        return Decimal(text.replace(",", ""))
    except InvalidOperation as exc:  # pragma: no cover - the patterns only pass digits
        raise ValueError(text) from exc


def _period(text: str) -> dt.date | None:
    m = _MONTH.search(text)
    if not m or m["mon"].lower() not in MONTHS:
        return None
    year = int(m["yy"])
    return dt.date(year + 2000 if year < 100 else year, MONTHS[m["mon"].lower()], 1)


def _add(into: dict[str, Decimal], label: str, amount: Decimal) -> None:
    """A repeated label adds up, so one line is never lost."""
    into[label] = into.get(label, ZERO) + amount


def _net(lines: Sequence[str]) -> Decimal | None:
    for i, line in enumerate(lines):
        if m := _NET_SAME.match(line):
            return money(m["net"])
        if line.startswith("Net Payable"):
            for near in (lines[i - 1] if i else "", lines[i + 1] if i + 1 < len(lines) else ""):
                if m := _NET_ONLY.match(near):
                    return money(m["net"])
    return None


def parse(raw_lines: Sequence[str]) -> ParsedSlip:
    lines = [" ".join(line.split()) for line in raw_lines if line.strip()]
    out = ParsedSlip(employer=lines[0] if lines else "")
    out.period = next((p for line in lines if (p := _period(line))), None)
    if out.period is None:
        out.problems.append("The month of this salary slip could not be read.")
    start = next((i for i, line in enumerate(lines) if _HEADER.match(line)), None)
    if start is None:
        out.problems.append("The earnings and deductions table was not found.")
        return out
    for line in lines[start + 1 :]:
        if m := _GROSS.match(line):
            out.gross = money(m["current"])
            out.total_deductions = money(m["deductions"])
            break
        if m := _ROW.match(line):
            _add(out.earnings, m["label"], money(m["second"] or m["first"]))
            if m["dlabel"]:
                _add(out.deductions, m["dlabel"], money(m["damount"]))
        else:
            out.problems.append("A line of the table was not understood.")
    else:
        out.problems.append("The gross earnings and gross deductions line was not found.")
    out.net = _net(lines)
    if out.net is None:
        out.problems.append("The net pay could not be read.")
    return out


def tie_out(slip: ParsedSlip) -> list[str]:
    """The ways the slip's own figures disagree; empty means it adds up."""
    if slip.gross is None or slip.total_deductions is None or slip.net is None:
        return ["The slip's totals could not be read."]
    problems = []
    if sum(slip.earnings.values(), ZERO) != slip.gross:
        problems.append("The earnings do not add up to the gross earnings.")
    if sum(slip.deductions.values(), ZERO) != slip.total_deductions:
        problems.append("The deductions do not add up to the gross deductions.")
    if slip.gross - slip.total_deductions != slip.net:
        problems.append("Gross earnings less deductions does not equal the net pay.")
    return problems


def credit_window(period: dt.date) -> tuple[dt.date, dt.date]:
    """Salary for a month lands in the account from the 25th of that month to the 15th after."""
    nxt = (period.replace(day=28) + dt.timedelta(days=4)).replace(day=15)
    return period.replace(day=1), nxt


def pick_credit(
    candidates: Sequence[tuple[str, dt.date]], period: dt.date
) -> tuple[str | None, str]:
    """Choose the bank credit that is this slip's net pay: (entry id, state).

    `candidates` are the credits of exactly the net amount in the window. One match is `matched`;
    several are `ambiguous` and the nearest to month end is taken only when it is unique."""
    if not candidates:
        return None, "unmatched"
    if len(candidates) == 1:
        return candidates[0][0], "matched"
    month_end = (period.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(1)
    ranked = sorted(candidates, key=lambda c: abs((c[1] - month_end).days))
    if abs((ranked[0][1] - month_end).days) == abs((ranked[1][1] - month_end).days):
        return None, "ambiguous"
    return ranked[0][0], "matched"
