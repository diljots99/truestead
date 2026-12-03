"""Gold-loan loan-to-value, trigger rates and alert hysteresis (research R17)."""

from __future__ import annotations

from decimal import Decimal

from pfm.loans.domain.values import HUNDRED, paisa

REARM_MARGIN_PP = Decimal(2)


def fineness_of_karat(karat: int) -> Decimal:
    """Parts per thousand of gold in a carat grade (22 carat is about 916.7)."""
    return (Decimal(karat) * 1000 / 24).quantize(Decimal("0.1"))


def ltv_percent(owed: Decimal, gold_value: Decimal | None) -> Decimal | None:
    """What is owed (principal plus accrued interest) as a share of the gold's value; None when
    the value is Unknown."""
    if gold_value is None or gold_value <= 0:
        return None
    return (owed * HUNDRED / gold_value).quantize(Decimal("0.1"))


def trigger_rate(owed: Decimal, weight_grams: Decimal, percent: Decimal | None) -> Decimal | None:
    """The rate per gram (of the pledge's purity) at which the loan reaches `percent`."""
    if percent is None or percent <= 0 or weight_grams <= 0:
        return None
    return paisa(owed / (weight_grams * percent / HUNDRED))


def next_alert(armed: bool, ratio: Decimal | None, threshold: Decimal | None) -> tuple[bool, bool]:
    """(raise now, armed afterwards). An alert fires once when the ratio reaches the threshold and
    is re-armed only after it falls clearly back below it."""
    if ratio is None or threshold is None:
        return False, armed
    if armed and ratio >= threshold:
        return True, False
    if not armed and ratio <= threshold - REARM_MARGIN_PP:
        return False, True
    return False, armed


def trigger_from_current(
    rate_per_gram: Decimal, owed: Decimal, gold_value: Decimal, percent: Decimal | None
) -> Decimal | None:
    """The rate per gram at which LTV reaches `percent`, scaling today's rate (all pledges move
    together, so one rate describes them)."""
    if percent is None or percent <= 0 or gold_value <= 0:
        return None
    return paisa(rate_per_gram * owed / (gold_value * percent / HUNDRED))
