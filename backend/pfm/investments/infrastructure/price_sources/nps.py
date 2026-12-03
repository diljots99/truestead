"""NPS scheme NAVs from a CSV with the columns SCHEME_CODE, NAV, DATE (ISO)."""

from __future__ import annotations

import csv
import datetime as dt
import io
from collections.abc import Iterator

from . import Quote, positive


def parse(text: str) -> Iterator[Quote]:
    for row in csv.DictReader(io.StringIO(text)):
        row = {(k or "").strip().upper(): (v or "").strip() for k, v in row.items()}
        nav = positive(row.get("NAV", ""))
        try:
            on = dt.date.fromisoformat(row.get("DATE", ""))
        except ValueError:
            continue
        if nav is None or not row.get("SCHEME_CODE"):
            continue
        yield Quote("nps_scheme_code", row["SCHEME_CODE"], on, nav, "INR", "nps_trust")
