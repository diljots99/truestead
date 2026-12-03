"""Pure-domain tests: status, allocation, SOA gate and matcher, LTV, guidance, calculators."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal as D

import pytest

from pfm.loans.domain import allocation, guidance, ltv, soa
from pfm.loans.domain import amortisation as engine
from pfm.loans.domain import calculators as calc
from pfm.loans.domain.amortisation import TermSpec
from pfm.loans.domain.implied_rate import implied_annual_rate, rate_differs
from pfm.loans.domain.soa import Candidate, SoaRowFact
from pfm.loans.domain.status import emi_status, outstanding_status
from pfm.loans.domain.values import ChargeRule

d = dt.date


def test_outstanding_status() -> None:
    assert (
        outstanding_status(
            has_basis=False,
            verified_through=None,
            as_of=d(2026, 1, 1),
            moved_since_verification=False,
        )
        == "Unknown"
    )
    assert (
        outstanding_status(
            has_basis=True,
            verified_through=None,
            as_of=d(2026, 1, 1),
            moved_since_verification=False,
        )
        == "Derived"
    )
    assert (
        outstanding_status(
            has_basis=True,
            verified_through=d(2026, 2, 1),
            as_of=d(2026, 1, 1),
            moved_since_verification=True,
        )
        == "Verified"
    )
    assert (
        outstanding_status(
            has_basis=True,
            verified_through=d(2025, 2, 1),
            as_of=d(2026, 1, 1),
            moved_since_verification=False,
        )
        == "Verified"
    )
    assert (
        outstanding_status(
            has_basis=True,
            verified_through=d(2025, 2, 1),
            as_of=d(2026, 1, 1),
            moved_since_verification=True,
        )
        == "Derived"
    )


def test_emi_status() -> None:
    today = d(2026, 6, 1)
    assert emi_status(due=d(2026, 5, 1), today=today, paid=True, bounced=False) == "paid"
    assert emi_status(due=d(2026, 5, 1), today=today, paid=False, bounced=True) == "bounced"
    assert emi_status(due=d(2026, 5, 1), today=today, paid=False, bounced=False) == "overdue"
    assert emi_status(due=d(2026, 7, 1), today=today, paid=False, bounced=False) == "upcoming"


def test_allocation() -> None:
    s = allocation.split_by_schedule(
        D("32500"),
        opening=D("2295000"),
        annual_rate=D("12"),
        method="monthly_reducing",
        last_date=d(2026, 4, 5),
        paid_on=d(2026, 5, 5),
    )
    assert (s.principal, s.interest, s.charges, s.total) == (
        D("9550.00"),
        D("22950.00"),
        D(0),
        D("32500.00"),
    )
    small = allocation.split_by_schedule(
        D("100"),
        opening=D("2295000"),
        annual_rate=D("12"),
        method="monthly_reducing",
        last_date=d(2026, 4, 5),
        paid_on=d(2026, 5, 5),
    )
    assert (small.principal, small.interest) == (D(0), D("100.00"))
    over = allocation.split_by_schedule(
        D("5000"),
        opening=D("1000"),
        annual_rate=D("12"),
        method="monthly_reducing",
        last_date=d(2026, 4, 5),
        paid_on=d(2026, 5, 5),
    )
    assert over.principal == D("1000") and over.total == D("5000")
    with pytest.raises(allocation.AllocationError):
        allocation.split_by_schedule(
            D("100"),
            opening=D("1000"),
            annual_rate=D("12"),
            method="monthly_reducing",
            last_date=d(2026, 4, 5),
            paid_on=d(2026, 5, 5),
            charges=D("200"),
        )
    with pytest.raises(allocation.AllocationError):
        allocation.check_split(D("10"), allocation.Split(D("5"), D("4"), D("0")))
    with pytest.raises(allocation.AllocationError):
        allocation.check_split(D("10"), allocation.Split(D("-5"), D("15"), D("0")))
    assert allocation.interest_first(D("1000"), D("300")).principal == D("700")
    assert allocation.interest_first(D("100"), D("300")).interest == D("100")
    assert allocation.interest_first(D("100"), D("-5")).interest == D("0")


def rows() -> list[SoaRowFact]:
    return [
        SoaRowFact(1, d(2026, 4, 1), "disbursal", D("100"), D(0), D(0), D("100")),
        SoaRowFact(2, d(2026, 4, 2), "capitalisation", D(0), D("10"), D(0), D("10")),
        SoaRowFact(3, d(2026, 4, 3), "adjustment", D("-5")),
        SoaRowFact(4, d(2026, 5, 5), "emi", D("30"), D("10"), D(0), D("40"), "REF1"),
        SoaRowFact(5, d(2026, 6, 5), "interest_only", D(0), D("5"), D(0), D("5")),
        SoaRowFact(6, d(2026, 6, 6), "charge", D(0), D(0), D("2"), D("2")),
        SoaRowFact(7, d(2026, 6, 7), "disbursal", D(0), D(0), D(0), D("20")),
        SoaRowFact(8, d(2026, 6, 8), "capitalisation", D(0), D(0), D(0), D("3")),
    ]


def test_soa_gate_and_matcher_and_causes() -> None:
    ok = soa.gate(D("1000"), D("1098"), rows())
    assert ok.passed, ok.reason
    bad = soa.gate(D("1000"), D("5"), rows())
    assert not bad.passed and "difference" in bad.reason
    cands = [
        Candidate("a", d(2026, 5, 6), D("40"), "REF1"),
        Candidate("b", d(2026, 6, 4), D("5")),
        Candidate("c", d(2026, 6, 4), D("5")),
        Candidate("t", d(2026, 6, 5), D("2"), taken=True),
        Candidate("far", d(2026, 1, 1), D("2")),
    ]
    proposals = soa.propose_matches(rows(), cands, 3)
    by = {p.row_no: p for p in proposals}
    assert by[4].entry_id == "a" and by[4].reasons == ["reference matches"]
    assert by[5].entry_id == "b"
    assert by[6].entry_id is None and by[6].difference == "missing_entry"
    assert 3 not in by
    assert soa.likely_causes(D("5"), True, True) and soa.likely_causes(D("0"), False, False) == []


def test_ltv_and_guidance_and_rates() -> None:
    assert ltv.fineness_of_karat(22) == D("916.7")
    assert ltv.ltv_percent(D("150000"), D("286260")) == D("52.4")
    assert ltv.ltv_percent(D("1"), None) is None and ltv.ltv_percent(D("1"), D("0")) is None
    assert ltv.trigger_rate(D("150000"), D("40"), D("70")) == D("5357.14")
    assert (
        ltv.trigger_rate(D("1"), D("0"), D("70")) is None
        and ltv.trigger_rate(D("1"), D("1"), None) is None
    )
    assert ltv.trigger_from_current(D("7156.5"), D("150000"), D("286260"), D("70")) is not None
    assert ltv.trigger_from_current(D("1"), D("1"), D("0"), D("70")) is None
    assert ltv.next_alert(True, D("80"), D("70")) == (True, False)
    assert ltv.next_alert(False, D("80"), D("70")) == (False, False)
    assert ltv.next_alert(False, D("60"), D("70")) == (False, True)
    assert ltv.next_alert(True, None, D("70")) == (False, True)
    assert (
        guidance.accrued_interest(D("1000"), None, "simple", d(2026, 1, 1), d(2026, 2, 1)) is None
    )
    assert guidance.accrued_interest(
        D("36500"), D("10"), "simple", d(2026, 1, 1), d(2026, 1, 11)
    ) == D("100.00")
    assert guidance.accrued_interest(
        D("1200"), D("12"), "compound", d(2026, 1, 1), d(2026, 3, 16)
    ) > D("24")
    assert guidance.instalment_suggestion(D("120000"), d(2026, 1, 1), d(2028, 1, 1)) == D("5000.00")
    assert guidance.instalment_suggestion(D("100"), d(2026, 1, 1), d(2026, 1, 1)) is None
    assert guidance.instalment_suggestion(D("100"), d(2026, 1, 1), d(2026, 1, 10)) == D("100.00")
    start, target = d(2026, 1, 1), d(2027, 1, 1)
    assert guidance.progress_state(D(0), D(100), start, None, start) == "no_target"
    assert guidance.progress_state(D(90), D(100), start, target, d(2026, 2, 1)) == "ahead"
    assert guidance.progress_state(D(10), D(100), start, target, d(2026, 7, 1)) == "behind"
    assert guidance.progress_state(D(50), D(100), start, target, d(2026, 7, 2)) == "on_track"
    assert implied_annual_rate(D("1000"), D("100000")) == D("12.0000")
    assert (
        implied_annual_rate(D("1"), D("0")) is None
        and implied_annual_rate(D("1"), D("1"), D("0")) is None
    )
    assert rate_differs(D("12"), D("11"), D("0.05")) and not rate_differs(None, D("1"), D("0.05"))


def test_charge_rule_and_calculators() -> None:
    rule = ChargeRule.from_json(
        {
            "percent": "2",
            "tax_percent": "18",
            "free_amount_per_year": "50000",
            "minimum_charge": "1000",
        }
    )
    assert rule.known and ChargeRule.from_json(None).known is False
    assert rule.charge_on(D("40000")) == (D(0), D(0))
    assert rule.charge_on(D("100000"), D("0")) == (D("1000.00"), D("180.00"))
    assert rule.charge_on(D("60000"), D("0"))[0] == D("1000.00")
    assert ChargeRule().charge_on(D("5")) == (D(0), D(0))
    assert (
        rule.to_json()["percent"] == "2"
        and ChargeRule.from_json({"applies_when": "after 1y"}).applies_when == "after 1y"
    )
    terms = [TermSpec(d(2026, 4, 1), D("13.5"), None, 36)]
    result = calc.part_payment(
        outstanding=D("480000"),
        as_of=d(2026, 4, 1),
        terms=terms,
        amount=D("200000"),
        paid_on=d(2026, 4, 1),
        emi_day=1,
        method=engine.MONTHLY_REDUCING,
        emi_up=False,
        rule=ChargeRule(),
    )
    tenure, emi = result.options
    assert tenure.months_saved > 0 and emi.new_emi < tenure.new_emi and emi.months_saved == 0
    assert not result.charge_known and len(result.assumptions) == 3
    with pytest.raises(engine.ScheduleError):
        calc.part_payment(
            outstanding=D("1"),
            as_of=d(2026, 4, 1),
            terms=terms,
            amount=D("2"),
            paid_on=d(2026, 4, 1),
            emi_day=1,
            method=engine.MONTHLY_REDUCING,
            emi_up=False,
            rule=ChargeRule(),
        )
    quote = calc.foreclosure(
        principal=D("1000"), accrued_interest=D("10"), rule=ChargeRule.from_json({"percent": "4"})
    )
    assert quote.total == D("1050.00") and len(quote.assumptions) == 1
    assert (
        len(
            calc.foreclosure(
                principal=D("1"), accrued_interest=D("0"), rule=ChargeRule()
            ).assumptions
        )
        == 2
    )
