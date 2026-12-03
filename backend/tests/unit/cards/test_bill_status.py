import datetime as dt
from decimal import Decimal

from pfm.cards.domain import bill_status as bs
from tests.unit.cards.conftest import bill, payment

DUE = dt.date(2026, 12, 7)


def run(b, payments, today):
    results, apps, unapplied = bs.evaluate([b], payments, today)
    return results[0], apps, unapplied


def test_paid_in_full_on_time_over_two_payments():
    b = bill()
    r, apps, _ = run(
        b,
        [payment("10000.00", dt.date(2026, 12, 1)), payment("13460.00", dt.date(2026, 12, 6))],
        dt.date(2026, 12, 6),
    )
    assert (r.status, r.on_time, r.remaining) == ("paid_in_full", True, Decimal(0))
    assert len(apps) == 2


def test_partly_paid_before_due_date():
    r, _, _ = run(bill(), [payment("10000.00", dt.date(2026, 12, 1))], dt.date(2026, 12, 2))
    assert r.status == "partly_paid"
    assert r.interest_warning is False


def test_paid_late_is_not_on_time():
    r, _, _ = run(bill(), [payment("23460.00", dt.date(2026, 12, 9))], dt.date(2026, 12, 10))
    assert (r.status, r.on_time) == ("paid_in_full", False)


def test_minimum_paid_after_due_date_warns_about_interest():
    r, _, _ = run(bill(), [payment("1180.00", dt.date(2026, 12, 5))], dt.date(2026, 12, 8))
    assert r.status == "minimum_paid"
    assert r.interest_warning is True
    assert r.remaining == Decimal("22280.00")


def test_overdue_below_minimum_and_with_nothing_paid():
    r, _, _ = run(bill(), [payment("500.00", dt.date(2026, 12, 5))], dt.date(2026, 12, 8))
    assert r.status == "overdue"
    r, _, _ = run(bill(), [], dt.date(2026, 12, 8))
    assert r.status == "overdue"


def test_due_and_nothing_due():
    r, _, _ = run(bill(), [], dt.date(2026, 12, 1))
    assert r.status == "due"
    r, _, _ = run(bill(total="-50.00", minimum="0"), [], dt.date(2026, 12, 8))
    assert (r.status, r.interest_warning, r.remaining) == ("nothing_due", False, Decimal(0))


def test_unconfirmed_payment_is_flagged_and_not_applied():
    r, apps, unapplied = run(bill(), [payment("23460.00", dt.date(2026, 12, 1), False)], DUE)
    assert r.status == "due"
    assert r.flags == ("payment_not_confirmed",)
    assert r.unconfirmed == Decimal("23460.00")
    assert apps == [] and unapplied == {}


def test_payment_on_statement_date_is_not_applied_to_that_bill():
    b = bill()
    _, apps, unapplied = run(b, [payment("500.00", b.statement_date)], DUE)
    assert apps == []
    assert list(unapplied.values()) == [Decimal("500.00")]


def test_oldest_bill_first_and_remainder_carries_over():
    old = bill(
        total="1000.00", minimum="100", statement=dt.date(2026, 10, 18), due=dt.date(2026, 11, 7)
    )
    new = bill(total="2000.00", minimum="100")
    results, apps, unapplied = bs.evaluate(
        [new, old], [payment("1500.00", dt.date(2026, 11, 20))], dt.date(2026, 11, 20)
    )
    by_bill = {a.bill_id: a.amount for a in apps}
    assert by_bill == {old.id: Decimal("1000.00"), new.id: Decimal("500.00")}
    assert all(v == 0 for v in unapplied.values())
    assert {r.bill_id: r.status for r in results}[old.id] == "paid_in_full"


def test_overpayment_stays_unapplied():
    b = bill(total="100.00", minimum="10")
    _, _, unapplied = run(b, [payment("150.00", dt.date(2026, 12, 1))], DUE)
    assert list(unapplied.values()) == [Decimal("50.00")]
