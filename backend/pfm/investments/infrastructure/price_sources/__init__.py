"""Price sources: each adapter parses one complete published file into `Quote`s.

Parsing is pure and tested on recorded files. Fetching goes through `fetch.get`, which only talks
to allow-listed hosts and sends nothing about the household or what it holds (a price file is a
public download of everything, filtered after it arrives).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation


@dataclass(frozen=True)
class Quote:
    identifier_type: str
    identifier: str
    on: dt.date
    price: Decimal
    currency: str = "INR"
    source: str = ""


@dataclass(frozen=True)
class MetalQuote:
    metal: str
    purity: str
    on: dt.date
    per_gram: Decimal
    source: str = "bullion_publisher"


def positive(text: str) -> Decimal | None:
    """A price as a Decimal, or None when it is not a positive number ("N.A.", "-", zero)."""
    try:
        value = Decimal(text.strip().replace(",", ""))
    except InvalidOperation:
        return None
    return value if value > 0 and value.is_finite() else None
