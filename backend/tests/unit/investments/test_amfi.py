from __future__ import annotations

import datetime as dt
from decimal import Decimal

from pfm.investments.infrastructure.price_sources import amfi

SAMPLE = """Scheme Code;ISIN 1;ISIN 2;Scheme Name;Net Asset Value;Date

Open Ended Schemes(Equity Scheme - Large Cap Fund)

Sample Mutual Fund
100001;INF000A00001;-;Sample Large Cap Fund - Growth;123.4567;27-Nov-2026
100002;-;-;Sample Debt Fund;N.A.;27-Nov-2026
100003;-;-;Sample Zero Fund;0;27-Nov-2026
100004;-;-;Bad Date Fund;10.5;not-a-date
"""


def test_parse_reads_valid_lines_and_skips_headers_and_bad_values():
    rows = list(amfi.parse(SAMPLE))
    assert rows == [
        amfi.Nav(
            "100001", "Sample Large Cap Fund - Growth", Decimal("123.4567"), dt.date(2026, 11, 27)
        )
    ]
