"""The multi-prepayment simulator (F13 plan Q1): parity with the single part-payment calculator."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from pfm.loans.application import simulator
from pfm.loans.application.errors import InputsUnknown
from pfm.loans.domain import calculators
from pfm.loans.domain.amortisation import TermSpec
from pfm.loans.domain.simulation import EMI, TENURE, Prepayment, simulate
from pfm.loans.domain.values import ChargeRule

D = Decimal
AS_OF = dt.date(2026, 12, 1)
TERMS = [TermSpec(AS_OF, D("9.5"), None, 120)]
RULE = {"percent": "2", "tax_percent": "18", "free_amount_per_year": None, "minimum_charge": None}


def state(**kw: object) -> dict[str, object]:
    base: dict[str, object] = {
        "outstanding": "1000000.00",
        "as_of": AS_OF.isoformat(),
        "terms": [
            {
                "effective_from": AS_OF.isoformat(),
                "annual_rate": "9.5",
                "emi": None,
                "tenure_months": 120,
            }
        ],
        "emi_day": 5,
        "method": "monthly_reducing",
        "emi_up": False,
        "charge_rule": RULE,
        "paid_this_year": "0",
    }
    base.update(kw)
    return base


def run(prepayments: list[Prepayment], option: str):  # type: ignore[no-untyped-def]
    return simulate(
        outstanding=D("1000000.00"),
        as_of=AS_OF,
        terms=TERMS,
        emi_day=5,
        method="monthly_reducing",
        emi_up=False,
        prepayments=prepayments,
        option=option,
    )


@pytest.mark.parametrize("option,kind", [(TENURE, "tenure"), (EMI, "emi")])
def test_single_prepayment_equals_the_part_payment_calculator(option: str, kind: str) -> None:
    reference = calculators.part_payment(
        outstanding=D("1000000.00"),
        as_of=AS_OF,
        terms=TERMS,
        amount=D("200000"),
        paid_on=AS_OF,
        emi_day=5,
        method="monthly_reducing",
        emi_up=False,
        rule=ChargeRule.from_json(RULE),
    )
    expected = next(o for o in reference.options if o.kind == kind)
    got = run([Prepayment(AS_OF, D("200000"))], option)
    assert got.interest_saved == expected.interest_saved
    assert got.end_date == expected.end_date
    assert got.new_emi == expected.new_emi
    assert got.total_interest == expected.total_interest


def test_no_prepayment_is_the_baseline() -> None:
    got = run([], TENURE)
    assert got.interest_saved == 0
    assert got.end_date == got.baseline_end
    assert got.new_emi == got.first_emi
    assert not got.closed or got.rows[-1].closing == 0


def test_two_prepayments_save_more_than_one() -> None:
    one = run([Prepayment(AS_OF, D("100000"))], TENURE)
    two = run(
        [Prepayment(AS_OF, D("100000")), Prepayment(dt.date(2027, 6, 10), D("100000"))], TENURE
    )
    assert two.interest_saved > one.interest_saved > 0
    assert two.end_date is not None and one.end_date is not None and two.end_date < one.end_date


def test_closing_early_reports_overpayment() -> None:
    got = run([Prepayment(AS_OF, D("1200000"))], TENURE)
    assert got.closed
    assert got.end_date == dt.date(2027, 1, 5)
    assert got.overpaid == D("200000.00")


def test_closing_mid_term_reports_the_end_and_leftover() -> None:
    got = run([Prepayment(dt.date(2027, 1, 20), D("5000000"))], TENURE)
    assert got.closed
    assert got.overpaid > 0


def test_reduce_emi_lowers_the_emi() -> None:
    got = run([Prepayment(AS_OF, D("300000"))], EMI)
    assert got.new_emi < got.first_emi
    assert got.end_date == got.baseline_end


def test_state_round_trip_and_charge() -> None:
    result = simulator.simulate_state(state(), [Prepayment(AS_OF, D("100000"))], "tenure")
    assert result.charge == D("2360.00")  # 2% plus 18% GST
    assert result.charge_known
    assert result.simulation.interest_saved > 0
    assert simulator.charge_for(state(), D("100000")) == D("2360.00")


def test_unknown_charge_rule_is_zero_and_flagged() -> None:
    result = simulator.simulate_state(
        state(charge_rule={}), [Prepayment(AS_OF, D("100000"))], "emi"
    )
    assert result.charge == 0
    assert not result.charge_known


def test_free_allowance_and_cumulative_charge() -> None:
    free = dict(RULE, free_amount_per_year="150000")
    result = simulator.simulate_state(
        state(charge_rule=free),
        [Prepayment(AS_OF, D("100000")), Prepayment(dt.date(2027, 2, 5), D("100000"))],
        "tenure",
    )
    # 50,000 beyond the allowance in the second payment: 2% = 1,000 plus 18% tax
    assert result.charge == D("1180.00")


def test_unschedulable_state_is_reported_as_unknown_inputs() -> None:
    bad = state(
        terms=[
            {
                "effective_from": AS_OF.isoformat(),
                "annual_rate": "9.5",
                "emi": "10.00",
                "tenure_months": None,
            }
        ]
    )
    with pytest.raises(InputsUnknown):
        simulator.simulate_state(bad, [], "tenure")


def test_an_emi_prepayment_after_the_last_instalment_keeps_the_emi() -> None:
    result = simulate(
        outstanding=D("100000"),
        as_of=AS_OF,
        terms=[TermSpec(AS_OF, D("9.5"), None, 6)],
        emi_day=5,
        method="monthly_reducing",
        emi_up=False,
        prepayments=[Prepayment(AS_OF + dt.timedelta(days=400), D("1000"))],
        option=EMI,
    )
    assert result.new_emi == result.first_emi


def test_state_for_refuses_a_loan_without_a_fixed_schedule(monkeypatch: pytest.MonkeyPatch) -> None:
    from types import SimpleNamespace

    from pfm.loans.application import schedule
    from pfm.loans.infrastructure.models import Loan

    odd = SimpleNamespace(repayment_pattern="bullet", emi_day=None)
    with pytest.raises(InputsUnknown, match="no fixed EMI"):
        simulator.state_for(odd, None, D("1"), AS_OF)  # type: ignore[arg-type]
    emi = SimpleNamespace(repayment_pattern=Loan.Pattern.EMI, emi_day=5)
    monkeypatch.setattr(schedule, "projection_terms", lambda loan, on: None)
    with pytest.raises(InputsUnknown, match="rate isn't recorded"):
        simulator.state_for(emi, None, D("1"), AS_OF)  # type: ignore[arg-type]
