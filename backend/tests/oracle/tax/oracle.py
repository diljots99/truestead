"""Independent, deliberately naive tax calculator (research R12). It shares no code with
pfm.tax.domain and is written from the worked examples of the synthetic (invented) rule set:
slab edges, rebate, cess and limits below are the invented numbers, typed by hand."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

D = Decimal


def _tax_by_walking(income: Decimal, edges: list[tuple[str | None, str]]) -> Decimal:
    tax = D(0)
    prev = D(0)
    for upto, rate in edges:
        top = income if upto is None else min(income, D(upto))
        if top > prev:
            tax += (top - prev) * D(rate)
        prev = D(upto) if upto is not None else prev
        if upto is not None and income <= D(upto):
            break
    return tax


OLD = [("100000", "0"), ("300000", "0.10"), ("600000", "0.20"), (None, "0.30")]
OLD_SENIOR = [("150000", "0"), ("350000", "0.10"), ("650000", "0.20"), (None, "0.30")]
NEW = [("200000", "0"), ("400000", "0.05"), ("800000", "0.15"), (None, "0.25")]


def _round10(x: Decimal) -> Decimal:
    return (x / 10).quantize(D(1), rounding=ROUND_HALF_UP) * 10


def tax(
    regime: str,
    salary: Decimal,
    interest: Decimal = Decimal(0),
    invest: Decimal = Decimal(0),
    health: Decimal = Decimal(0),
    senior: bool = False,
) -> Decimal:
    std = D(40000) if regime == "old" else D(60000)
    base = salary - min(std, salary) if salary > 0 else D(0)
    gross = base + interest
    if regime == "old":
        inv = min(invest, D(150000))
        hl = min(health, D(50000) if senior else D(25000))
        gross -= inv + hl
        edges = OLD_SENIOR if senior else OLD
        threshold, cap = D(200000), D(10000)
    else:
        edges = NEW
        threshold, cap = D(500000), D(25000)
    income = _round10(max(D(0), gross))
    t = _tax_by_walking(income, edges)
    if income <= threshold:
        t -= min(t, cap)
    elif t > income - threshold:
        t = income - threshold
    if income > D(5000000):
        t += t * D("0.10")
    return t + t * D("0.04")
