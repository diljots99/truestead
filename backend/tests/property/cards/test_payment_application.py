import datetime as dt
import uuid
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pfm.cards.domain.bill_status import Bill, Payment, apply_payments

pytestmark = pytest.mark.property
money = st.integers(0, 10**7).map(lambda n: Decimal(n) / 100)
day = st.integers(0, 120).map(lambda n: dt.date(2026, 1, 1) + dt.timedelta(days=n))


@given(
    bills=st.lists(st.tuples(day, money), min_size=1, max_size=4),
    payments=st.lists(st.tuples(day, money, st.booleans()), max_size=6),
)
def test_application_invariants(bills, payments):
    bill_objs = [Bill(uuid.uuid4(), d, d + dt.timedelta(days=20), t, Decimal(0)) for d, t in bills]
    pays = [Payment(uuid.uuid4(), d, a, ok) for d, a, ok in payments]
    apps, unapplied = apply_payments(bill_objs, pays)
    for bill in bill_objs:
        assert sum((a.amount for a in apps if a.bill_id == bill.id), Decimal(0)) <= bill.total_due
    for p in pays:
        applied = sum((a.amount for a in apps if a.payment_id == p.id), Decimal(0))
        if p.confirmed:
            assert applied + unapplied[p.id] == p.amount
            assert applied <= p.amount
        else:
            assert applied == 0
    # oldest first: a later bill is paid only once every earlier eligible bill is full
    ordered = sorted(bill_objs, key=lambda b: (b.statement_date, str(b.id)))
    for p in (x for x in pays if x.confirmed):
        mine = [a for a in apps if a.payment_id == p.id]
        for a in mine:
            idx = next(i for i, b in enumerate(ordered) if b.id == a.bill_id)
            for earlier in ordered[:idx]:
                if p.date > earlier.statement_date:
                    total = sum(
                        (
                            x.amount
                            for x in apps
                            if x.bill_id == earlier.id
                            and (x.payment_date, str(x.payment_id)) <= (p.date, str(p.id))
                        ),
                        Decimal(0),
                    )
                    assert total == earlier.total_due
