"""Parse the AMFI daily NAV file (semicolon separated, one scheme per line).

Layout (older): Scheme Code;ISIN 1;ISIN 2;Scheme Name;Net Asset Value;Date.
Layout (current): Scheme Code;ISIN 1;ISIN 2;Scheme Name;Plan;Option;Net Asset Value;Date. The plan
and option are folded into the name, so two schemes of one fund stay apart.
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
    isin: str | None = None


def parse(text: str) -> Iterator[Nav]:
    for line in text.splitlines():
        parts = [p.strip() for p in line.split(";")]
        if len(parts) < 6 or not parts[0].isdigit():
            continue
        # the NAV and date are the last two columns in both layouts
        name = parts[3] if len(parts) == 6 else " - ".join(p for p in parts[3:-2] if p)
        try:
            nav = Decimal(parts[-2])
            on = dt.datetime.strptime(parts[-1], "%d-%b-%Y").replace(tzinfo=dt.UTC).date()
        except (InvalidOperation, ValueError):
            continue
        if nav <= 0:
            continue
        isin = next((p for p in parts[1:3] if p and p != "-"), None)
        yield Nav(parts[0], name, nav, on, isin)
