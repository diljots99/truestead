"""Parse the AMFI daily NAV file (semicolon separated, one scheme per line).

Layout: Scheme Code;ISIN Div Payout/Growth;ISIN Div Reinvestment;Scheme Name;Net Asset Value;Date.
Header and section lines (fund house names, scheme categories) have no numeric scheme code and are
skipped. A NAV that is not a number ("N.A.") is skipped, never read as zero.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation


@dataclass(frozen=True)
class Nav:
    scheme_code: str
    name: str
    nav: Decimal
    on: dt.date


def parse(text: str) -> Iterator[Nav]:
    for line in text.splitlines():
        parts = [p.strip() for p in line.split(";")]
        if len(parts) < 6 or not parts[0].isdigit():
            continue
        try:
            nav = Decimal(parts[4])
            on = dt.datetime.strptime(parts[5], "%d-%b-%Y").replace(tzinfo=dt.UTC).date()
        except (InvalidOperation, ValueError):
            continue
        if nav <= 0:
            continue
        yield Nav(parts[0], parts[3], nav, on)
