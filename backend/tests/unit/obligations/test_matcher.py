# ruff: noqa: B008
"""T065: matcher tolerance, window, ambiguity reasons."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal as Dec

from pfm.obligations.domain.matcher import (
    LineFacts,
    OccurrenceFacts,
    evaluate,
    payee_matches,
    tolerance,
)

D = dt.date


def occ(amount=Dec("1000"), fixed=True, label="City Power", cp=None, due=D(2026, 12, 5)):
    return OccurrenceFacts("o1", due, amount, fixed, label, cp)


def line(amount="1000", day=D(2026, 12, 5), text="UPI City Power bill"):
    return LineFacts("l1", "e1", day, Dec(amount), text)


def test_tolerance_rules() -> None:
    assert tolerance(Dec(1000), fixed=True) == 0
    assert tolerance(Dec(1000), fixed=False) == Dec(10)  # 1% equals the floor
    assert tolerance(Dec(100), fixed=False) == Dec(10)  # the floor wins
    assert tolerance(Dec(5000), fixed=False) == Dec(50)


def test_exact_for_fixed_and_not_for_off_by_a_rupee() -> None:
    assert evaluate(occ(), line()).exact
    off = evaluate(occ(), line("1001"))
    assert off is not None and not off.exact and off.amount == Dec(1001)


def test_variable_amount_within_tolerance() -> None:
    cand = evaluate(occ(fixed=False), line("1008"))
    assert cand is not None and cand.exact and cand.amount == Dec(1000)
    low = evaluate(occ(fixed=False), line("995"))
    assert low is not None and low.exact and low.amount == Dec(995)


def test_partial_and_over_payment() -> None:
    part = evaluate(occ(), line("400"))
    assert part is not None and not part.exact and part.amount == Dec(400)
    assert "partial" in " ".join(part.reasons)
    over = evaluate(occ(), line("1500"))
    assert over is not None and over.amount == Dec(1500) and "credit" in " ".join(over.reasons)


def test_unknown_amount_is_never_exact() -> None:
    cand = evaluate(occ(amount=None), line("777"))
    assert cand is not None and not cand.exact and cand.amount == Dec(777)


def test_window_is_fifteen_days() -> None:
    assert evaluate(occ(), line(day=D(2026, 12, 20))) is not None
    assert evaluate(occ(), line(day=D(2026, 12, 21))) is None
    assert evaluate(occ(), line(day=D(2026, 11, 20))) is not None
    assert evaluate(occ(), line(day=D(2026, 11, 19))) is None


def test_payee_must_match() -> None:
    assert evaluate(occ(), line(text="Grocery store")) is None
    assert payee_matches(occ(label="x", cp="Tata Power"), "neft tata power delhi")
    assert not payee_matches(occ(label="", cp=None), "anything")


def test_closer_dates_score_higher() -> None:
    near = evaluate(occ(), line(day=D(2026, 12, 5)))
    far = evaluate(occ(), line(day=D(2026, 12, 18)))
    assert near.score > far.score
