"""Bullion rates per gram from a CSV with METAL, PURITY, RATE, DATE (ISO).

A purity the publisher leaves out is derived by the valuation from the purity-factor table, not
guessed here; a rate that is not a positive number is skipped.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
from collections.abc import Iterator

from . import MetalQuote, positive

METALS = {"gold", "silver"}


def parse(text: str) -> Iterator[MetalQuote]:
    for row in csv.DictReader(io.StringIO(text)):
        row = {(k or "").strip().upper(): (v or "").strip() for k, v in row.items()}
        metal = row.get("METAL", "").lower()
        rate = positive(row.get("RATE", ""))
        try:
            on = dt.date.fromisoformat(row.get("DATE", ""))
        except ValueError:
            continue
        if metal not in METALS or rate is None or not row.get("PURITY"):
            continue
        yield MetalQuote(metal, row["PURITY"], on, rate)
