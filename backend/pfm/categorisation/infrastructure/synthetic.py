"""A synthetic month of household spending with the expected category of every line (T005).

The oracle (`expected_ref`) is what a person would choose, so the accuracy of the starter rules
can be measured (SC-001). Invented merchants and amounts only: no real financial data.
"""

from __future__ import annotations

import datetime as dt
import random
from dataclasses import dataclass
from decimal import Decimal

# (narration, expected category template_ref, lowest and highest amount in rupees)
MERCHANTS: tuple[tuple[str, str, int, int], ...] = (
    ("UPI/DR/{n}/ZOMATO/HDFC/zomato@icici", "exp.food.delivery", 150, 900),
    ("UPI/DR/{n}/SWIGGY/HDFC/swiggy@axis", "exp.food.delivery", 150, 900),
    ("UPI/DR/{n}/BIGBASKET/HDFC/bigbasket@icici", "exp.groceries", 400, 3500),
    ("POS/D-MART/{n}", "exp.groceries", 300, 4000),
    ("UPI/DR/{n}/UBER/HDFC/uber@axis", "exp.transport", 80, 700),
    ("UPI/DR/{n}/NETFLIX/HDFC/netflix@icici", "exp.entertainment", 199, 649),
    ("BILLPAY/AIRTEL/{n}", "exp.utilities", 299, 999),
    ("MYSTERY SHOP {n}", "", 50, 1500),
)


@dataclass(frozen=True)
class SyntheticLine:
    date: dt.date
    description: str
    amount: Decimal
    account_index: int
    expected_ref: str  # "" when nobody could tell (a line that stays for the person to decide)


def generate_month(
    month_start: dt.date, count: int = 300, accounts: int = 8, seed: int = 11
) -> list[SyntheticLine]:
    """`count` lines across `accounts` accounts, the same every time for a given seed."""
    rng = random.Random(seed)  # noqa: S311  (synthetic test data, not security)
    out = []
    for i in range(count):
        narration, ref, low, high = MERCHANTS[rng.randrange(len(MERCHANTS))]
        out.append(
            SyntheticLine(
                date=month_start + dt.timedelta(days=rng.randrange(0, 28)),
                description=narration.format(n=f"{rng.randrange(10**11, 10**12)}"),
                amount=Decimal(rng.randrange(low * 100, high * 100)) / 100,
                account_index=i % accounts,
                expected_ref=ref,
            )
        )
    return out
