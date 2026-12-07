from __future__ import annotations

import datetime as dt
from decimal import Decimal

from pfm.optimizer.domain import cost
from pfm.optimizer.domain.model import Restrictions
from pfm.optimizer.infrastructure.adapters.loan_simulator import LoanSimulator
from tests.unit.optimizer.fakes import AS_OF, ScriptedSimulator, make_loan, snapshot, tax_old

D = Decimal
SIM = LoanSimulator()


def test_charge_with_gst_is_two_point_three_six_percent() -> None:
    loan = make_loan("p", "300000", "13.5", 36, charge_pct="2")
    prof = cost.profile(SIM, loan, snapshot([loan]))
    assert prof.charge.rate_on_amount == D("0.023600")
    out = cost.outcome(SIM, loan, snapshot([loan]), D("100000"), "reduce_tenure")
    assert out.charge == D("2360.00")
    assert out.net_saved == out.gross_saved + out.tax_effect - D("2360.00")


def test_unrecorded_charge_is_unknown_not_zero() -> None:
    loan = make_loan("p", "300000", "13.5", 36)
    prof = cost.profile(SIM, loan, snapshot([loan]))
    assert prof.charge.rate is None and prof.charge.rate_on_amount is None


def test_lock_in_minimum_and_yearly_limit_make_a_loan_not_eligible() -> None:
    lock = make_loan(
        "l", "300000", "12", 36, restrictions=Restrictions(lock_in_end=dt.date(2027, 3, 1))
    )
    e = cost.eligibility(lock, AS_OF)
    assert e.status == "not_eligible" and e.eligible_from == dt.date(2027, 3, 1)
    used = make_loan(
        "u",
        "300000",
        "12",
        36,
        restrictions=Restrictions(max_per_year=D(100000), used_this_year=D(100000)),
    )
    assert cost.eligibility(used, AS_OF).reason is not None
    assert cost.eligibility(make_loan("o", "300000", "12", 36), AS_OF).status == "eligible"
    prof = cost.profile(SIM, lock, snapshot([lock]))
    assert prof.eligibility.status == "not_eligible" and prof.net_saving_per_rupee is None


def test_nothing_outstanding_is_not_eligible() -> None:
    loan = make_loan("z", "300000", "12", 36)
    import dataclasses

    empty = dataclasses.replace(loan, outstanding_principal=D(0))
    assert cost.eligibility(empty, AS_OF).reason == "This loan has nothing outstanding."


def test_option_policy_follows_the_lender() -> None:
    only_emi = make_loan(
        "e", "300000", "12", 36, restrictions=Restrictions(permitted_options=("reduce_emi",))
    )
    assert cost.option_for(only_emi, "reduce_tenure") == "reduce_emi"
    none_allowed = make_loan(
        "n", "300000", "12", 36, restrictions=Restrictions(permitted_options=())
    )
    assert cost.option_for(none_allowed, "reduce_emi") == "reduce_tenure"
    both = make_loan("b", "300000", "12", 36)
    assert cost.option_for(both, "reduce_emi") == "reduce_emi"
    assert (
        cost.option_for(make_loan("r", "1000", "12", 12, kind="card_revolving"), "reduce_emi")
        == "reduce_tenure"
    )


def test_unworkable_loan_is_listed_with_the_reason() -> None:
    loan = make_loan("p", "300000", "13.5", 36)
    prof = cost.profile(ScriptedSimulator({"300000"}), loan, snapshot([loan]))
    assert prof.eligibility.status == "not_eligible" and "rate" in (prof.note or "")


def test_alternative_difference_in_percentage_points() -> None:
    loan = make_loan("h", "2000000", "8.5", 180, tax_category="home_loan_self_occupied")
    for alt, expected in (("0.0508", "0.870000"), ("0.065", "-0.550000")):
        prof = cost.profile(SIM, loan, snapshot([loan], alternative=alt, tax=tax_old()))
        assert prof.alternative_difference_pp == D(expected)
    assert cost.profile(SIM, loan, snapshot([loan])).alternative_difference_pp is None
