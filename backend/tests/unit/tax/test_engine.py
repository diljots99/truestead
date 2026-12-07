from __future__ import annotations

from dataclasses import replace

from pfm.tax.domain import compare, engine
from pfm.tax.domain.rules.model import RuleSet
from pfm.tax.domain.types import (
    DeductionItem,
    Facts,
    GainItem,
    IncomeItem,
    LossItem,
    PropertyItem,
    SalaryItem,
    SourceRef,
)

from .conftest import D


def facts(**kw: object) -> Facts:
    base = dict(financial_year=2090, age=40, salary=(SalaryItem("Acme", D(1200000)),))
    base.update(kw)
    return Facts(**base)  # type: ignore[arg-type]


def test_both_regimes_and_lower_marked(rules: RuleSet) -> None:
    f = facts(deductions=(DeductionItem("PPF", "ppf", D(150000)),))
    old = engine.compute(f, rules, "old")
    new = engine.compute(f, rules, "new")
    assert old.gross_total_income == 1200000 - 40000
    assert new.gross_total_income == 1200000 - 60000
    assert "s_invest" in old.sections_applied
    assert "s_invest" not in new.sections_applied
    cmp = compare.compare(old, new)
    assert cmp.lower_regime in ("old", "new")
    assert cmp.difference == abs(old.total_tax - new.total_tax)


def test_old_only_section_is_not_available_in_new(rules: RuleSet) -> None:
    new = engine.compute(facts(deductions=(DeductionItem("PPF", "ppf", D(50000)),)), rules, "new")
    line = next(d for d in new.deductions if d.section == "s_invest")
    assert line.available is False and line.amount == 0


def test_compare_tie_goes_to_new(rules: RuleSet) -> None:
    f = facts(salary=())
    cmp = compare.compare(engine.compute(f, rules, "old"), engine.compute(f, rules, "new"))
    assert cmp.lower_regime == "new" and cmp.difference == 0


def test_deductions_are_capped_at_income(rules: RuleSet) -> None:
    f = facts(
        salary=(SalaryItem("A", D(100000)),), deductions=(DeductionItem("PPF", "ppf", D(150000)),)
    )
    old = engine.compute(f, rules, "old")
    assert old.taxable_income == 0
    assert any(d.id == "deduction.cap" for d in old.deductions)


def test_group_limit_and_age_variant(rules: RuleSet) -> None:
    f = facts(
        age=65,
        deductions=(
            DeductionItem("EPF", "epf", D(100000)),
            DeductionItem("PPF", "ppf", D(100000)),
            DeductionItem("Health", "health_premium", D(60000)),
        ),
    )
    rows = {r.section: r for r in engine.deduction_results(f, rules, "old")}
    assert rows["s_invest"].allowed == 150000 and rows["s_invest"].excess == 50000
    assert rows["s_invest"].room == 0
    assert rows["s_health"].allowed == 50000 and rows["s_health"].room == 0
    young = {r.section: r for r in engine.deduction_results(replace(f, age=30), rules, "old")}
    assert young["s_health"].allowed == 25000


def test_confirmed_section_and_possibly_eligible(rules: RuleSet) -> None:
    from pfm.tax.domain import deductions as ded

    items = (
        DeductionItem("Charity", "unclassified", D(10000), section="s_donation"),
        DeductionItem("Mystery", "unclassified", D(5000)),
        DeductionItem("Bad", "x", D(1), section="not_a_section"),
    )
    f = facts(deductions=items)
    rows = {r.section: r for r in engine.deduction_results(f, rules, "old")}
    assert rows["s_donation"].allowed == 10000 and rows["s_donation"].room is None
    assert [i.label for i in ded.possibly_eligible(items, rules)] == ["Mystery", "Bad"]


def test_salary_job_change_applies_standard_deduction_once(rules: RuleSet) -> None:
    f = facts(salary=(SalaryItem("A", D(30000)), SalaryItem("B", D(30000))))
    head = engine.compute(f, rules, "old").heads[0]
    assert head.total == 60000 - 40000
    assert sum(1 for ln in head.lines if ln.id == "salary.standard") == 1


def test_standard_deduction_cannot_exceed_salary(rules: RuleSet) -> None:
    head = engine.compute(facts(salary=(SalaryItem("A", D(10000)),)), rules, "old").heads[0]
    assert head.total == 0


def test_exemptions_form16_owner_and_formula(rules: RuleSet) -> None:
    f = facts(
        salary=(SalaryItem("A", D(500000), exemptions={"e_travel": D(30000), "e_rent": D(90000)}),),
        exemption_inputs={},
    )
    old = engine.compute(f, rules, "old")
    assert old.heads[0].total == 500000 - 20000 - 40000  # capped, formula one not applied
    assert any("chartered accountant" in x for x in old.flags)
    new = engine.compute(f, rules, "new")
    line = next(ln for ln in new.heads[0].lines if ln.id == "exemption.e_travel")
    assert line.available is False and line.amount == 0
    owner = engine.compute(facts(exemption_inputs={"e_travel": D(5000)}), rules, "old")
    assert (
        next(ln for ln in owner.heads[0].lines if ln.id == "exemption.e_travel").status
        == "owner_entered"
    )


def test_house_property_self_occupied_let_out_and_loss_limit(rules: RuleSet) -> None:
    f = facts(
        properties=(
            PropertyItem("Home", "self_occupied", interest_paid=D(300000)),
            PropertyItem(
                "Flat",
                "let_out",
                rent_received=D(120000),
                municipal_tax=D(10000),
                interest_paid=D(500000),
            ),
        )
    )
    old = engine.compute(f, rules, "old")
    hp = old.heads[1]
    assert hp.total == -200000  # limited
    assert old.carry_forward["house_property"] > 0
    new = engine.compute(f, rules, "new")
    assert new.heads[1].total == 0
    positive = engine.compute(
        facts(properties=(PropertyItem("Flat", "let_out", rent_received=D(100000)),)), rules, "old"
    )
    assert positive.heads[1].total == 70000


def test_losses_brought_forward(rules: RuleSet) -> None:
    f = facts(
        properties=(PropertyItem("Flat", "let_out", rent_received=D(100000)),),
        income=(IncomeItem("Shop", "business", D(50000)),),
        losses=(
            LossItem("house_property", D(100000)),
            LossItem("business", D(80000)),
            LossItem("capital_gains", D(7)),
        ),
    )
    c = engine.compute(f, rules, "old")
    assert c.heads[1].total == 0 and c.carry_forward["house_property"] == 30000
    assert c.heads[4].total == 0 and c.carry_forward["business"] == 30000
    assert c.carry_forward["capital_gains"] == 7


def test_capital_gains_special_rate_exemption_and_normal_rate(rules: RuleSet) -> None:
    gains = (
        GainItem("Fund", "listed_equity", "2088-01-01", "2090-06-01", D(500000), D(300000)),  # long
        GainItem(
            "Fund2", "listed_equity", "2090-01-01", "2090-06-01", D(150000), D(100000)
        ),  # short
        GainItem("Gold", "other", "2090-01-01", "2090-06-01", D(60000), D(10000)),  # normal rate
        GainItem("Odd", "weird", "2090-01-01", "2090-06-01", D(1), D(0)),
    )
    c = engine.compute(facts(salary=(), gains=gains), rules, "new")
    # long: 200000 - 100000 exemption = 100000 at 10%; short: 50000 at 20%
    assert c.special_rate_income == 150000
    assert c.tax_before_rebate - 0 >= 10000 + 10000
    assert any("Odd" in x for x in c.flags)
    assert c.heads[2].total == 150000 + 50000


def test_marginal_rate_is_a_fraction(rules: RuleSet) -> None:
    rate = engine.marginal_rate(facts(salary=(SalaryItem("A", D(2000000)),)), rules, "old")
    assert rate == D("0.3") * D("1.04")


def test_surcharge_applies_above_the_band(rules: RuleSet) -> None:
    c = engine.compute(facts(salary=(SalaryItem("A", D(9000000)),)), rules, "new")
    assert c.surcharge > 0
    assert c.cess == (c.tax_before_rebate - c.rebate + c.surcharge) * D("0.04")


def test_refs_of_collects_sources(rules: RuleSet) -> None:
    ref = SourceRef("ledger", "txn", "t1")
    f = facts(
        salary=(SalaryItem("A", D(100000), source_refs=(ref,)),),
        deductions=(DeductionItem("PPF", "ppf", D(1), source_refs=(ref,)),),
    )
    refs = engine.refs_of(engine.compute(f, rules, "old"))
    assert refs["salary.0"] == (ref,) and refs["deduction.s_invest"] == (ref,)
    assert ref.as_dict()["kind"] == "txn"


def test_cheaper_old_regime_is_marked_old(rules: RuleSet) -> None:
    base = engine.compute(facts(), rules, "old")
    cheaper = replace(base, total_tax=base.total_tax - 10)
    assert compare.compare(cheaper, base) == compare.Comparison("old", D(10))


def test_small_house_property_loss_is_not_limited(rules: RuleSet) -> None:
    f = facts(properties=(PropertyItem("Home", "self_occupied", interest_paid=D(50000)),))
    c = engine.compute(f, rules, "old")
    assert c.heads[1].total == -50000 and "house_property" not in c.carry_forward


def test_line_actual_is_amount_less_projected() -> None:
    from pfm.tax.domain.types import Line

    assert Line("x", "x", "x", D(100), projected=D(40)).actual == 60
