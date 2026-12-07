import datetime as dt
from decimal import Decimal as Dec

import pytest

from pfm.insurance.domain import claims as c
from pfm.insurance.domain.types import RuleError

D = dt.date


def ev(kind, amount=None):
    return c.ClaimEventFact(kind, D(2026, 3, 1), amount)


def claim(kind="reimbursement", events=(), paid=None, claimed=Dec("62000")):
    return c.ClaimFact("c", kind, D(2026, 3, 1), claimed, paid, tuple(events))


def test_status_is_latest_event():
    assert c.status([]) == "filed"
    assert c.status([ev("filed"), ev("queried")]) == "queried"


def test_counted_amounts():
    settled = claim(events=[ev("filed"), ev("approved", Dec("58000")), ev("settled", Dec("55500"))])
    assert c.counted_amount(settled) == Dec("55500")
    assert c.counted_amount(claim(events=[ev("approved", Dec("58000"))])) == Dec("58000")
    assert c.counted_amount(claim(events=[ev("filed")])) == Dec("0")
    assert c.counted_amount(claim(events=[ev("filed"), ev("rejected")])) == Dec("0")
    assert c.counted_amount(claim(events=[ev("rejected"), ev("closed")])) == Dec("0")
    assert c.counted_amount(claim("cashless", paid=Dec("40000"))) == Dec("40000")
    assert c.counted_amount(claim("cashless", paid=None)) == Dec("0")


def test_remaining_cover_reduced_never_negative():
    settled = claim(events=[ev("settled", Dec("55500"))])
    assert c.remaining_cover(Dec("500000"), None, [settled]) == Dec("444500")
    assert c.remaining_cover(Dec("500000"), Dec("50000"), [settled]) == Dec("494500")
    big = claim("cashless", paid=Dec("900000"))
    assert c.remaining_cover(Dec("500000"), None, [big]) == Dec("0")
    assert c.remaining_cover(None, None, [settled]) is None


def test_cashless_reduces_without_postings():
    assert c.remaining_cover(Dec("500000"), None, [claim("cashless", paid=Dec("100000"))]) == Dec(
        "400000"
    )


def test_deduction():
    assert c.deduction(Dec("62000"), Dec("55500")) == Dec("6500")
    assert c.deduction(Dec("100"), Dec("120")) == Dec("0")


def test_check_event():
    c.check_event("filed", Dec("1"), None, None, False, "reimbursement")
    c.check_event("settled", Dec("100"), Dec("90"), None, True, "reimbursement")
    c.check_event("settled", Dec("100"), Dec("90"), None, False, "cashless")
    c.check_event("settled", Dec("100"), Dec("120"), "interest added", True, "reimbursement")
    for args in [
        ("nope", Dec("1"), None, None, False, "cashless"),
        ("settled", Dec("1"), None, None, True, "cashless"),
        ("settled", Dec("1"), Dec("1"), None, False, "reimbursement"),
        ("settled", Dec("1"), Dec("2"), "", True, "reimbursement"),
    ]:
        with pytest.raises(RuleError):
            c.check_event(*args)
