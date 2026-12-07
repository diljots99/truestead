import datetime as dt
from decimal import Decimal

from pfm.insurance.domain import renewal as r
from pfm.insurance.domain import values as v

D = dt.date


def test_next_term_one_year_and_other_lengths():
    assert r.next_term(D(2026, 2, 1), D(2027, 1, 31)) == (D(2027, 2, 1), D(2028, 1, 31))
    assert r.next_term(D(2026, 1, 1), D(2026, 6, 30)) == (D(2026, 7, 1), D(2026, 12, 28))
    assert r.next_term(None, D(2026, 6, 30)) == (D(2026, 7, 1), None)
    assert r.next_term(D(2026, 1, 1), None) == (None, None)


def test_renewal_row_states():
    today = D(2026, 12, 10)
    assert r.renewal_row("p", D(2027, 1, 14), today).days_left == 35
    assert r.renewal_row("p", D(2027, 1, 14), today).state == "upcoming"
    assert r.renewal_row("p", today, today).state == "due_today"
    assert r.renewal_row("p", D(2026, 12, 1), today).state == "expired"


def test_no_claim_bonus_carry():
    assert r.carry_no_claim_bonus(Decimal("10"), False) == Decimal("10")
    assert r.carry_no_claim_bonus(Decimal("10"), True) == Decimal("0")
    assert r.carry_no_claim_bonus(None, True) is None


def test_values_latest_stale_unknown():
    vals = [
        v.Stated(Decimal("100"), D(2025, 1, 1), "fund", "annual_statement"),
        v.Stated(Decimal("112400"), D(2026, 6, 1), "fund", "annual_statement"),
    ]
    today = D(2026, 12, 1)
    got = v.view(vals, Decimal("100000"), today)
    assert (got.amount, got.difference, got.stale, got.status) == (
        Decimal("112400"),
        Decimal("12400"),
        False,
        "known",
    )
    assert v.view(vals, None, today).difference is None
    assert v.view(vals, Decimal("1"), D(2027, 9, 2)).stale is True
    assert v.view(vals, Decimal("1"), D(2027, 9, 1)).stale is False
    none = v.view([], Decimal("5"), today)
    assert (none.amount, none.status, none.stale) == (None, "unknown", False)
    assert v.latest(vals, D(2025, 6, 1)).amount == Decimal("100")
    assert v.latest(vals, D(2024, 1, 1)) is None
