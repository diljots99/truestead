"""Insights domain: recurring detection, detectors, UPI aggregation (T110, T120, T129)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

import pytest

from pfm.insights.domain import detectors as d
from pfm.insights.domain import recurring as r
from pfm.insights.domain import upi

D = dt.date
P = uuid.uuid4()


def occ(*dates: dt.date, amount: str = "499.00") -> list[r.Occurrence]:
    return [r.Occurrence(uuid.uuid4(), x, Decimal(amount)) for x in dates]


@pytest.mark.parametrize(
    ("dates", "frequency"),
    [
        ([D(2026, 9, 1), D(2026, 9, 8), D(2026, 9, 15), D(2026, 9, 22)], "weekly"),
        ([D(2026, 8, 5), D(2026, 9, 5), D(2026, 10, 5), D(2026, 11, 5)], "monthly"),
        ([D(2026, 2, 10), D(2026, 5, 10), D(2026, 8, 10)], "quarterly"),
        ([D(2024, 3, 3), D(2025, 3, 3), D(2026, 3, 3)], "yearly"),
        ([D(2026, 8, 5), D(2026, 9, 5), D(2026, 11, 5)], "monthly"),  # one missed month
    ],
)
def test_bands_are_detected(dates: list[dt.date], frequency: str) -> None:
    found = r.detect(P, occ(*dates))
    assert found is not None and found.frequency == frequency and found.amount_class == "fixed"


def test_next_expected_dates() -> None:
    found = r.detect(P, occ(D(2026, 8, 31), D(2026, 9, 30), D(2026, 10, 31)))
    assert found is not None and found.next_expected == D(2026, 11, 30)
    assert r.next_date("weekly", D(2026, 1, 1)) == D(2026, 1, 8)
    assert r.next_date("yearly", D(2024, 2, 29)) == D(2025, 2, 28)


def test_too_few_chaotic_and_wild_amounts_propose_nothing() -> None:
    assert r.detect(P, occ(D(2026, 9, 5), D(2026, 10, 5))) is None
    assert r.detect(P, occ(D(2026, 1, 5), D(2026, 1, 20), D(2026, 4, 9), D(2026, 4, 13))) is None
    mixed = [
        r.Occurrence(uuid.uuid4(), D(2026, m, 5), Decimal(a))
        for m, a in ((8, "100"), (9, "900"), (10, "100"))
    ]
    assert r.detect(P, mixed) is None
    zero = [r.Occurrence(uuid.uuid4(), D(2026, m, 5), Decimal(0)) for m in (8, 9, 10)]
    assert r.detect(P, zero) is None


def test_varying_amounts_and_signature_changes() -> None:
    varying = [
        r.Occurrence(uuid.uuid4(), D(2026, m, 5), Decimal(a))
        for m, a in ((8, "1000"), (9, "1200"), (10, "1100"))
    ]
    found = r.detect(P, varying)
    assert found is not None and found.amount_class == "variable"
    fixed = r.detect(P, occ(D(2026, 8, 5), D(2026, 9, 5), D(2026, 10, 5)))
    assert fixed is not None and fixed.signature != found.signature
    assert (
        fixed.signature == r.detect(P, occ(D(2026, 8, 5), D(2026, 9, 5), D(2026, 10, 5))).signature
    )  # type: ignore[union-attr]


def spend(
    day: int,
    amount: str,
    payee: uuid.UUID | None = P,
    account: uuid.UUID | None = None,
    hour: int = 12,
) -> d.Spend:
    return d.Spend(
        uuid.uuid4(),
        D(2026, 11, day),
        Decimal(amount),
        payee,
        account,
        dt.datetime(2026, 11, day, hour, tzinfo=dt.UTC),
    )


def test_new_payee_needs_amount_history_and_no_earlier_payments() -> None:
    s = spend(20, "9000")
    assert d.new_payee(s, [], D(2026, 6, 1), Decimal(5000)) is not None
    assert d.new_payee(spend(20, "100"), [], D(2026, 6, 1), Decimal(5000)) is None
    assert d.new_payee(s, [], D(2026, 10, 1), Decimal(5000)) is None  # under 90 days of history
    assert d.new_payee(s, [], None, Decimal(5000)) is None
    assert d.new_payee(s, [spend(1, "10")], D(2026, 6, 1), Decimal(5000)) is None
    assert d.new_payee(spend(20, "9000", payee=None), [], D(2026, 6, 1), Decimal(5000)) is None


def test_duplicate_same_payee_amount_account_within_window() -> None:
    acct = uuid.uuid4()
    first, second = spend(10, "500", account=acct, hour=9), spend(10, "500", account=acct, hour=20)
    found = d.duplicate(second, [first], 24)
    assert found is not None and len(found.entry_ids) == 2
    assert d.duplicate(spend(12, "500", account=acct), [first], 24) is None
    assert d.duplicate(second, [spend(10, "501", account=acct)], 24) is None
    assert d.duplicate(second, [spend(10, "500", account=uuid.uuid4())], 24) is None
    assert d.duplicate(spend(10, "500", payee=None), [first], 24) is None
    assert d.duplicate(first, [first], 24) is None
    dateonly = d.Spend(uuid.uuid4(), D(2026, 11, 10), Decimal(500), P, acct)
    assert d.duplicate(
        dateonly, [d.Spend(uuid.uuid4(), D(2026, 11, 10), Decimal(500), P, acct)], 24
    )


def test_category_and_fee_spikes_respect_history_guard_and_floor() -> None:
    cid = uuid.uuid4()
    prev = [Decimal(1000), Decimal(1100), Decimal(900)]
    assert d.category_spike(cid, "2026-11", Decimal(5000), prev, 50, Decimal(2000), 3) is not None
    assert d.category_spike(cid, "2026-11", Decimal(5000), prev[:2], 50, Decimal(2000), 3) is None
    assert d.category_spike(cid, "2026-11", Decimal(1400), prev, 50, Decimal(2000), 3) is None
    assert (
        d.category_spike(cid, "2026-11", Decimal(2500), prev, 50, Decimal(2000), 3) is None
    )  # under the floor
    assert d.fee_spike("2026-11", Decimal(500), [Decimal(100)] * 3, 100, 3) is not None
    assert d.fee_spike("2026-11", Decimal(150), [Decimal(100)] * 3, 100, 3) is None
    assert d.fee_spike("2026-11", Decimal(500), [Decimal(0)] * 3, 100, 3) is None
    assert d.fee_spike("2026-11", Decimal(500), [Decimal(100)], 100, 3) is None


def test_upi_totals_and_every_breakdown_sums_to_the_total() -> None:
    a, b = uuid.uuid4(), uuid.uuid4()
    txns = [
        upi.UpiTxn(uuid.uuid4(), Decimal(-100), a, "Shop", "shop@x", None, None, False),
        upi.UpiTxn(uuid.uuid4(), Decimal(-50), a, "Shop", "shop@x", None, None, False),
        upi.UpiTxn(uuid.uuid4(), Decimal(-30), b, "Ravi", "ravi@y", None, None, True),
        upi.UpiTxn(uuid.uuid4(), Decimal(70), b, "Ravi", "ravi@y", None, None, True),
        upi.UpiTxn(uuid.uuid4(), Decimal(-999), None, "", "", None, None, False, own_transfer=True),
    ]
    t = upi.totals(txns)
    assert t["outflow"] == 180 and t["inflow"] == 70 and t["net"] == -110
    assert t["own_transfers"] == 999 and t["people"] == 100 and t["merchants"] == 150
    for by in ("payee", "vpa", "category", "account"):
        rows = upi.breakdown(txns, by)
        assert sum(Decimal(str(x["outflow"])) for x in rows) == t["outflow"]
        assert sum(Decimal(str(x["inflow"])) for x in rows) == t["inflow"]
    assert upi.breakdown(txns, "payee")[0]["label"] == "Shop"
    assert (
        upi.breakdown(
            [upi.UpiTxn(uuid.uuid4(), Decimal(-1), None, "", "", None, None, False)], "vpa"
        )[0]["label"]
        == "No UPI ID"
    )


def test_two_dates_are_too_few_to_classify() -> None:
    assert r.classify_frequency([D(2026, 9, 1), D(2026, 10, 1)]) is None
