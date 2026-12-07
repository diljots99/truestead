from __future__ import annotations

import datetime as dt

from pfm.tax.domain import advance_tax as adv
from pfm.tax.domain import clubbing, documents, foreign, reconcile, whatif
from pfm.tax.domain.rules.model import RuleSet
from pfm.tax.domain.types import DeductionItem, Facts, SalaryItem, SourceRef

from .conftest import D


def test_schedule_under_threshold_has_a_reason(rules: RuleSet) -> None:
    s = adv.schedule(rules.advance, D(5000), [], dt.date(2090, 7, 1))
    assert not s.applies and "threshold" in (s.reason or "") and s.instalments == ()


def test_schedule_shortfall_and_interest(rules: RuleSet) -> None:
    pay = [(dt.date(2090, 6, 1), D(10000)), (dt.date(2090, 12, 1), D(20000))]
    s = adv.schedule(rules.advance, D(100000), pay, dt.date(2090, 10, 20))
    first, second, third, fourth = s.instalments
    assert first.cumulative_due == 15000 and first.paid == 10000 and first.shortfall == 5000
    assert first.past_due and first.interest_estimate == D(5000) * D("0.01") * 5
    assert second.shortfall == 45000 - 10000 and second.interest_estimate is not None
    assert not third.past_due and third.interest_estimate is None
    assert fourth.paid == 30000
    assert adv.liability_for_advance(D(10), D(30)) == 0
    assert adv.liability_for_advance(D(100), D(30)) == 70


def test_schedule_without_interest_rule_or_shortfall(content: dict, rules: RuleSet) -> None:
    from dataclasses import replace

    no_interest = replace(rules.advance, interest_rate_per_month=None)
    s = adv.schedule(no_interest, D(100000), [], dt.date(2091, 1, 1))
    assert all(i.interest_estimate is None for i in s.instalments)
    paid = adv.schedule(
        rules.advance, D(100000), [(dt.date(2090, 6, 1), D(100000))], dt.date(2091, 1, 1)
    )
    assert all(i.interest_estimate is None and i.shortfall == 0 for i in paid.instalments)
    same_month = adv.schedule(rules.advance, D(100000), [], dt.date(2090, 6, 15))
    assert not same_month.instalments[0].past_due


def test_whatif_deduction_changes_old_not_new(rules: RuleSet) -> None:
    facts = Facts(2090, 40, salary=(SalaryItem("A", D(1200000)),))
    out = whatif.run(
        facts, rules, (whatif.HypotheticalItem("deduction", D(50000), "s_invest", "PPF"),)
    )
    old = next(r for r in out.regimes if r.regime == "old")
    new = next(r for r in out.regimes if r.regime == "new")
    assert old.change < 0 and new.change == 0 and new.unavailable_items == ("PPF",)
    assert old.unavailable_items == ()


def test_whatif_excess_is_no_benefit_and_unknown_section(rules: RuleSet) -> None:
    facts = Facts(
        2090,
        40,
        salary=(SalaryItem("A", D(1200000)),),
        deductions=(DeductionItem("EPF", "epf", D(140000)),),
    )
    items = (
        whatif.HypotheticalItem("deduction", D(50000), "s_invest"),
        whatif.HypotheticalItem("deduction", D(1000), "nope", "Odd"),
    )
    out = whatif.run(facts, rules, items)
    assert [(n.amount, n.reason) for n in out.no_benefit] == [
        (D(40000), "exceeds the section limit")
    ]
    assert all("Odd" in r.unavailable_items for r in out.regimes)


def test_whatif_income_exemption_and_regime_flip(rules: RuleSet) -> None:
    facts = Facts(2090, 40, salary=(SalaryItem("A", D(300000)),))
    items = (
        whatif.HypotheticalItem("income", D(900000)),
        whatif.HypotheticalItem("exemption", D(1000), "e_travel"),
    )
    out = whatif.run(facts, rules, items)
    assert {r.regime for r in out.regimes} == {"old", "new"}
    assert out.lower_base in ("old", "new") and out.lower_scenario in ("old", "new")
    assert "recommendation" in whatif.SCENARIO_LABEL


def test_whatif_does_not_mutate_facts(rules: RuleSet) -> None:
    facts = Facts(2090, 40)
    whatif.apply(facts, (whatif.HypotheticalItem("deduction", D(1), "s_invest"),))
    assert facts.deductions == ()


def row(cat: str, name: str, amt: int) -> documents.AisRow:
    return documents.AisRow(cat, name, dt.date(2090, 4, 1), dt.date(2091, 3, 31), D(amt))


def fact(cat: str, name: str, amt: int, id_: str = "1") -> reconcile.PlatformFact:
    return reconcile.PlatformFact(cat, name, D(amt), SourceRef("ledger", "txn", id_))


def test_reconcile_all_outcomes() -> None:
    rows = (
        row("interest", "Bank A", 1000),
        row("interest", "Bank B", 2000),
        row("dividend", "Co C", 300),
        row("interest", "Bank D", 500),
    )
    facts = (
        fact("interest", "bank  a", 1000, "a"),
        fact("interest", "Bank B", 1500, "b"),
        fact("dividend", "Company C Ltd", 300, "c"),  # different name, same amount: matched
        fact("interest", "Bank Z", 77, "z"),  # platform only
    )
    rec = reconcile.reconcile(rows, facts)
    assert [i.status for i in rec.items] == ["matched", "differs", "matched", "missing_in_platform"]
    assert rec.items[1].suggestion and "1500" in rec.items[1].suggestion
    assert [f.ref.id for f in rec.platform_only] == ["z"]
    assert reconcile.total_difference(rec) == D(500) + D(500)


def test_tie_out_for_every_document_kind() -> None:
    ok = documents.Form16("E", 2090, D(100), {}, (D(1), D(2)), D(3))
    bad = documents.Form16("E", 2090, D(100), {}, (D(1), D(2)), D(4))
    assert (
        documents.status(ok) == documents.READ and documents.status(bad) == documents.NEEDS_REVIEW
    )
    slip = documents.SalarySlip("E", "2090-04", D(100), (D(10), D(5)), D(85))
    assert documents.tie_out(slip) == []
    assert documents.tie_out(documents.SalarySlip("E", "2090-04", D(100), (D(10),), D(80)))
    ch = documents.Challan("advance_tax", dt.date(2090, 6, 1), (D(90), D(10)), D(100))
    assert documents.tie_out(ch) == []
    assert documents.tie_out(
        documents.Challan("advance_tax", dt.date(2090, 6, 1), (D(90),), D(100))
    )
    rows = (documents.AisRow("i", "B", dt.date(2090, 4, 1), dt.date(2090, 4, 30), D(10), D(1)),)
    assert documents.tie_out(documents.AisDocument("ais", 2090, rows, D(10), D(1))) == []
    assert documents.tie_out(documents.AisDocument("ais", 2090, rows, D(11), D(2))) == [
        "The items do not add up to the stated total.",
        "The tax deducted on the items does not add up to the stated total.",
    ]
    assert documents.tie_out(documents.AisDocument("form_26as", 2090, rows, D(10))) == []


def test_foreign_listing_follows_the_rule_set(rules: RuleSet) -> None:
    h = foreign.ForeignHolding("US ETF", "US", D(1000), "USD", {"peak_date": "2090-05-01"})
    assert foreign.listing((h,), rules) == [
        {
            "holding": "US ETF",
            "country": "US",
            "value": "1000 USD",
            "peak_date": "2090-05-01",
            "closing_date": "",
        }
    ]
    assert foreign.income_flag((), False) is None
    assert "outside India" in (foreign.income_flag((h,), False) or "")
    assert foreign.income_flag((), True)


def test_clubbing_flags_only() -> None:
    f = clubbing.GiftOrJointFact("Gift", "gift_to_spouse", D(1))
    out = clubbing.flags((f, clubbing.GiftOrJointFact("x", "other", D(1))))
    assert len(out) == 1 and "Not moved" in out[0]


def test_months_late_counts_a_started_month(rules: RuleSet) -> None:
    on_day = adv.schedule(rules.advance, D(100000), [], dt.date(2090, 7, 15))
    assert on_day.instalments[0].interest_estimate == D(15000) * D("0.01") * 1
    after = adv.schedule(rules.advance, D(100000), [], dt.date(2090, 7, 16))
    assert after.instalments[0].interest_estimate == D(15000) * D("0.01") * 2
