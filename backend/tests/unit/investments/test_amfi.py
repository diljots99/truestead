from __future__ import annotations

import datetime as dt
from decimal import Decimal

from pfm.investments.infrastructure.price_sources import amfi

OLD = """Scheme Code;ISIN 1;ISIN 2;Scheme Name;Net Asset Value;Date

Open Ended Schemes(Equity Scheme - Large Cap Fund)

Sample Mutual Fund
100001;INF000A00001;-;Sample Large Cap Fund - Growth;123.4567;27-Nov-2026
100002;-;-;Sample Debt Fund;N.A.;27-Nov-2026
100003;-;-;Sample Zero Fund;0;27-Nov-2026
100004;-;-;Bad Date Fund;10.5;not-a-date
"""

CURRENT = """Scheme Code;ISIN 1;ISIN 2;Scheme Name;Plan;Option;Net Asset Value;Date

Open Ended Schemes(Equity Scheme - ELSS)

Sample Mutual Fund
200001;INF000A00002;-;Sample Tax Saver Fund;Direct Plan;Growth Option;45.5000;08-Dec-2026
200002;-;INF000A00003;Sample Tax Saver Fund;Regular Plan;IDCW Option;N.A.;08-Dec-2026
200003;-;-;Sample Plain Fund;;Growth Option;10.0000;08-Dec-2026
"""


def test_parse_reads_valid_lines_and_skips_headers_and_bad_values() -> None:
    rows = list(amfi.parse(OLD))
    assert rows == [
        amfi.Nav(
            "100001",
            "Sample Large Cap Fund - Growth",
            Decimal("123.4567"),
            dt.date(2026, 11, 27),
            "INF000A00001",
        )
    ]


def test_parse_reads_the_layout_with_plan_and_option_columns() -> None:
    rows = list(amfi.parse(CURRENT))
    assert [(r.scheme_code, r.name, r.nav, r.isin) for r in rows] == [
        (
            "200001",
            "Sample Tax Saver Fund - Direct Plan - Growth Option",
            Decimal("45.5000"),
            "INF000A00002",
        ),
        ("200003", "Sample Plain Fund - Growth Option", Decimal("10.0000"), None),
    ]
