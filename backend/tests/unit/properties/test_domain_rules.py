"""Worked examples from the spec for the pure property rules (spec numbers, R3 to R9)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal as D
from uuid import UUID

import pytest

from pfm.common.money import Money
from pfm.properties.domain import (
    ageing,
    allocation,
    bills,
    late_fee,
    pnl,
    schedule,
    settlement,
    shares,
    utility,
)
from pfm.properties.domain.money import paise, percent2, rate4


def term(**kw: object) -> schedule.Term:
    base: dict[str, object] = {
        "effective_from": date(2026, 12, 1),
        "base_rent": D("25000"),
        "due_day": 5,
        "escalation_kind": "percent",
        "escalation_value": D("5"),
        "escalation_interval_months": 12,
    }
    base.update(kw)
    return schedule.Term(**base)  # type: ignore[arg-type]


def test_rounding_helpers() -> None:
    assert paise(D("1.005")) == D("1.01")
    assert rate4(D("8.00005")) == D("8.0001")
    assert percent2(D("3.745")) == D("3.75")


def test_schedule_escalates_after_twelve_months() -> None:
    rows = schedule.build_schedule(date(2026, 12, 1), None, [term()], date(2028, 1, 31))
    assert len(rows) == 14
    assert rows[0].amount == D("25000.00") and rows[0].basis == "contract"
    assert rows[0].due_date == date(2026, 12, 5)
    assert rows[11].amount == D("25000.00")
    assert rows[12].amount == D("26250.00") and rows[12].basis == "escalated"
    assert rows[12].period == date(2027, 12, 1)


def test_schedule_compounds_and_amount_escalation_and_anchor() -> None:
    rows = schedule.build_schedule(date(2026, 12, 1), None, [term()], date(2029, 12, 1))
    assert rows[24].amount == D("27562.50")
    fixed = term(escalation_kind="amount", escalation_value=D("1000"))
    r = schedule.build_schedule(date(2026, 12, 1), None, [fixed], date(2028, 12, 1))
    assert r[12].amount == D("26000.00") and r[24].amount == D("27000.00")
    anchored = term(escalation_anchor=date(2027, 4, 1))
    r = schedule.build_schedule(date(2026, 12, 1), None, [anchored], date(2027, 5, 1))
    assert r[3].amount == D("25000.00") and r[4].amount == D("26250.00")


def test_schedule_stops_at_end_and_uses_new_term_versions() -> None:
    new = term(effective_from=date(2027, 3, 1), base_rent=D("30000"), escalation_kind="none")
    rows = schedule.build_schedule(
        date(2026, 12, 1), date(2027, 4, 30), [term(), new], date(2030, 1, 1)
    )
    assert len(rows) == 5
    assert [r.amount for r in rows[-2:]] == [D("30000.00")] * 2
    assert rows[-1].basis == "contract"


def test_schedule_before_first_term_uses_first_term_and_month_end_dates() -> None:
    late = term(effective_from=date(2027, 1, 1), escalation_kind="none")
    rows = schedule.build_schedule(date(2026, 12, 1), None, [late], date(2026, 12, 31))
    assert rows[0].amount == D("25000.00")
    assert schedule.add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)


@pytest.mark.parametrize(
    "kw",
    [
        {"due_day": 29},
        {"base_rent": D("-1")},
        {"escalation_kind": "weird"},
        {"escalation_value": None},
        {"escalation_interval_months": 0},
    ],
)
def test_term_validation(kw: dict[str, object]) -> None:
    with pytest.raises(schedule.ScheduleError):
        schedule.build_schedule(date(2026, 12, 1), None, [term(**kw)], date(2027, 1, 1))


def test_schedule_needs_terms() -> None:
    with pytest.raises(schedule.ScheduleError):
        schedule.build_schedule(date(2026, 12, 1), None, [], date(2027, 1, 1))


def item(i: str, kind: str, period: date, due: date, amount: str) -> allocation.OpenItem:
    return allocation.OpenItem(i, kind, period, due, D(amount))


def test_allocation_oldest_first_then_advance() -> None:
    items = [
        item("rent2", "rent", date(2027, 1, 1), date(2027, 1, 5), "25000"),
        item("rent1", "rent", date(2026, 12, 1), date(2026, 12, 5), "25000"),
        item("fee1", "late_fee", date(2026, 12, 1), date(2026, 12, 5), "500"),
        item("zero", "rent", date(2026, 11, 1), date(2026, 11, 5), "0"),
    ]
    res = allocation.allocate_payment(D("30000"), items)
    assert [a.item_id for a in res.applied] == ["fee1", "rent1", "rent2"]
    assert [a.amount for a in res.applied] == [D("500"), D("25000"), D("4500")]
    assert res.advance == D("0")
    assert allocation.allocate_payment(D("80000"), items).advance == D("29500")
    assert allocation.allocate_payment(D("0"), items).applied == ()


def test_allocation_rejects_negative() -> None:
    with pytest.raises(ValueError):
        allocation.allocate_payment(D("-1"), [])


def test_rent_status() -> None:
    today = date(2027, 2, 1)
    s = allocation.rent_status
    assert s(D("100"), D("0"), date(2027, 1, 5), today, 5, waived=True) == "waived"
    assert s(D("100"), D("100"), date(2027, 1, 5), today, 5) == "received"
    assert s(D("100"), D("100"), date(2027, 3, 5), today, 5) == "paid_in_advance"
    assert s(D("100"), D("40"), date(2027, 1, 5), today, 5) == "partly_received"
    assert s(D("100"), D("0"), date(2027, 1, 5), today, 5) == "overdue"
    assert s(D("100"), D("0"), date(2027, 1, 30), today, 5) == "expected"


def test_ageing_buckets() -> None:
    today = date(2027, 6, 1)
    items = [
        ageing.Overdue(date(2027, 5, 20), D("10")),
        ageing.Overdue(date(2027, 4, 20), D("20")),
        ageing.Overdue(date(2027, 3, 20), D("30")),
        ageing.Overdue(date(2027, 1, 1), D("40")),
        ageing.Overdue(date(2027, 7, 1), D("50")),  # not yet due
        ageing.Overdue(date(2027, 1, 1), D("0")),
    ]
    out = ageing.age_arrears(items, today)
    assert out == {"0-30": D("10"), "31-60": D("20"), "61-90": D("30"), "over-90": D("40")}


RULE = late_fee.LateFeeRule(("rent",), 5, "fixed", D("500"), date(2027, 1, 1))


def over(due: date, amount: str = "25000", kind: str = "rent") -> late_fee.OverdueItem:
    return late_fee.OverdueItem(kind, due.replace(day=1), due, D(amount))


def test_late_fee_bases_grace_cap_and_gates() -> None:
    asof = date(2027, 2, 15)
    due = date(2027, 2, 5)
    fixed = late_fee.compute_late_fee(RULE, over(due), asof)
    assert fixed and fixed.amount == D("500.00")
    per_day = late_fee.LateFeeRule(("rent",), 5, "per_day", D("50"), date(2027, 1, 1))
    got = late_fee.compute_late_fee(per_day, over(due), asof)
    assert got and got.amount == D("250.00") and "5 days" in got.computation
    pct = late_fee.LateFeeRule(("rent",), 0, "percent_of_overdue", D("2"), date(2027, 1, 1))
    got = late_fee.compute_late_fee(pct, over(due), asof)
    assert got and got.amount == D("500.00")
    capped = late_fee.LateFeeRule(("rent",), 0, "per_day", D("100"), date(2027, 1, 1), D("300"))
    got = late_fee.compute_late_fee(capped, over(due), asof)
    assert got and got.amount == D("300.00") and "capped" in got.computation
    assert late_fee.compute_late_fee(RULE, over(due), date(2027, 2, 9)) is None  # in grace
    assert late_fee.compute_late_fee(RULE, over(date(2026, 12, 5)), asof) is None  # before start
    assert late_fee.compute_late_fee(RULE, over(due, kind="utilities"), asof) is None
    assert late_fee.compute_late_fee(RULE, over(due, amount="0"), asof) is None
    off = late_fee.LateFeeRule(("rent",), 5, "fixed", D("500"), date(2027, 1, 1), active=False)
    assert late_fee.compute_late_fee(off, over(due), asof) is None
    zero = late_fee.LateFeeRule(("rent",), 0, "fixed", D("0"), date(2027, 1, 1))
    assert late_fee.compute_late_fee(zero, over(due), asof) is None


def test_total_late_fee_and_no_rule() -> None:
    items = [over(date(2027, 2, 5)), over(date(2027, 1, 5)), over(date(2027, 2, 14))]
    assert late_fee.total_late_fee(RULE, items, date(2027, 2, 15)) == D("1000.00")
    assert late_fee.total_late_fee(None, items, date(2027, 2, 15)) == D("0.00")


def test_settlement_spec_example() -> None:
    s = settlement.settle_deposit(D("75000"), [settlement.Deduction("cost", D("11500"), "t1")])
    assert s.refund == D("63500") and s.shortfall == D("0") and s.released == D("75000")


def test_settlement_shortfall_and_validation() -> None:
    ded = [settlement.Deduction("arrears", D("60000")), settlement.Deduction("cost", D("20000"))]
    s = settlement.settle_deposit(D("75000"), ded)
    assert s.refund == D("0") and s.shortfall == D("5000")
    assert [d.amount for d in s.deductions] == [D("60000"), D("15000")]
    over_all = settlement.settle_deposit(D("10"), [*ded])
    assert over_all.deductions[0].amount == D("10") and over_all.shortfall == D("79990")
    with pytest.raises(settlement.SettlementError):
        settlement.settle_deposit(D("-1"), [])
    with pytest.raises(settlement.SettlementError):
        settlement.settle_deposit(D("1"), [settlement.Deduction("cost", D("0"))])


def test_utility_spec_example() -> None:
    line = utility.bill_utility(D("4210"), D("4390"), D("8.0000"))
    assert line.units == D("180") and line.amount == D("1440.00") and not line.estimated
    assert utility.bill_utility(D("1"), D("2"), D("1"), estimated=True).estimated


def test_utility_rate_derivation_and_refusals() -> None:
    assert utility.derive_rate(D("10000"), D("1000"), D("1200")) == D("7.5000")
    with pytest.raises(utility.UtilityError):
        utility.derive_rate(D("10000"), D("0"), D("0"))
    with pytest.raises(utility.UtilityError):
        utility.derive_rate(D("100"), D("200"), D("10"))
    with pytest.raises(utility.UtilityError):
        utility.derive_rate(D("100"), D("-1"), D("10"))
    with pytest.raises(utility.UtilityError):
        utility.units_used(D("10"), D("5"))
    with pytest.raises(utility.UtilityError):
        utility.bill_utility(D("1"), D("2"), D("-1"))


def test_shared_meter_split_is_exact() -> None:
    parts = utility.allocate_shared(D("100.00"), [D(1), D(1), D(1)])
    assert sum(parts) == D("100.00")
    with pytest.raises(utility.UtilityError):
        utility.allocate_shared(D("1"), [])


def test_pnl_spec_example() -> None:
    p = pnl.compute_pnl(
        D("300000"),
        {"repairs": D("48000"), "tax": D("40000")},
        {},
        D("8000000"),
        D("6000000"),
        D("180000"),
        None,
    )
    assert p.total_expenses == D("88000.00") and p.noi == D("212000.00")
    assert p.gross_yield == D("3.75") and p.net_yield == D("2.65")
    assert p.after_interest == D("32000.00")
    assert p.gross_yield_on_cost == D("5.00") and p.net_yield_on_cost == D("3.53")
    assert p.vacancy_loss is None


def test_pnl_recoveries_unknown_value_and_vacancy() -> None:
    p = pnl.compute_pnl(
        D("100"), {"utilities": D("40")}, {"utilities": D("15")}, None, None, D("0"), D("12.345")
    )
    assert p.expenses == {"utilities": D("25.00")} and p.noi == D("75.00")
    assert p.gross_yield is None and p.net_yield_on_cost is None
    assert p.vacancy_loss == D("12.35")
    assert pnl.compute_pnl(D("1"), {}, {}, D("0"), None, D("0"), None).gross_yield is None


def test_vacancy_loss_basis_order() -> None:
    assert pnl.vacancy_loss(15, D("30000"), D("20000")) == D("15000.00")
    assert pnl.vacancy_loss(15, None, D("20000")) == D("10000.00")
    assert pnl.vacancy_loss(15, None, None) is None


A, B = UUID(int=1), UUID(int=2)


def test_shares_validation_and_split() -> None:
    half = [shares.Share(A, D("50")), shares.Share(B, D("50"))]
    assert shares.validate_shares(half) == tuple(half)
    parts = shares.split(Money("100.01", "INR"), half)
    assert sum(p.amount for p in parts.values()) == D("100.01")
    for bad in (
        [],
        [shares.Share(A, D("50")), shares.Share(A, D("50"))],
        [shares.Share(A, D("0")), shares.Share(B, D("100"))],
        [shares.Share(A, D("60")), shares.Share(B, D("30"))],
    ):
        with pytest.raises(shares.ShareError):
            shares.validate_shares(bad)


def test_share_set_in_force() -> None:
    s1 = shares.ShareSet(date(2026, 1, 1), (shares.Share(A, D("100")),))
    s2 = shares.ShareSet(date(2027, 1, 1), (shares.Share(B, D("100")),))
    assert shares.in_force([s1, s2], date(2026, 6, 1)) is s1
    assert shares.in_force([s1, s2], date(2027, 6, 1)) is s2
    assert shares.in_force([s1, s2], date(2025, 6, 1)) is None


def test_bill_totals() -> None:
    lines = [bills.Line("rent", D("25000.00")), bills.Line("utility", D("1440.00"))]
    assert bills.bill_total(lines) == D("26440.00")
    bills.check_issue(D("26440.00"), lines)
    with pytest.raises(bills.BillError):
        bills.check_issue(D("1"), lines)
    with pytest.raises(bills.BillError):
        bills.bill_total([])
    with pytest.raises(bills.BillError):
        bills.bill_total([bills.Line("nope", D("1"))])
    with pytest.raises(bills.BillError):
        bills.check_issue(D("-5"), [bills.Line("adjustment", D("-5"))])
