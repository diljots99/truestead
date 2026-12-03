"""Exchange end-of-day close prices from a bhavcopy-style CSV: NSE first, BSE as the fallback.

Columns (header required): SYMBOL, SERIES, CLOSE, DATE (ISO). Only equity series (EQ, BE, SM) are
read. A close that is not a positive number is skipped, never read as zero.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
from collections.abc import Iterator

from . import Quote, positive

EQUITY_SERIES = {"EQ", "BE", "SM"}


def parse(
    text: str, *, source: str = "nse_eod", identifier_type: str = "nse_symbol"
) -> Iterator[Quote]:
    for row in csv.DictReader(io.StringIO(text)):
        row = {(k or "").strip().upper(): (v or "").strip() for k, v in row.items()}
        if row.get("SERIES", "EQ") not in EQUITY_SERIES:
            continue
        price = positive(row.get("CLOSE", ""))
        try:
            on = dt.date.fromisoformat(row.get("DATE", ""))
        except ValueError:
            continue
        symbol = row.get("SYMBOL", "")
        if price is None or not symbol:
            continue
        yield Quote(identifier_type, symbol, on, price, "INR", source)


def parse_bse(text: str) -> Iterator[Quote]:
    """The BSE file has the same columns; its SYMBOL is the numeric scrip code."""
    return parse(text, source="bse_eod", identifier_type="bse_code")


def with_fallback(nse: str, bse: str) -> list[Quote]:
    """NSE prices, plus BSE prices for any instrument NSE did not publish that day."""
    quotes = list(parse(nse))
    seen = {(q.identifier, q.on) for q in quotes}
    quotes += [q for q in parse_bse(bse) if (q.identifier, q.on) not in seen]
    return quotes
