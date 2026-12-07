from __future__ import annotations

import datetime as dt
from decimal import Decimal

from pfm.optimizer.domain import tax_effect as tx
from pfm.optimizer.domain.model import Tax, TaxLimit, TaxPerson
from pfm.optimizer.infrastructure.adapters.loan_simulator import LoanSimulator
from tests.unit.optimizer.fakes import PERSON, make_loan, tax_old

D = Decimal


def home(**kw):  # type: ignore[no-untyped-def]
    return make_loan("h", "2000000", "8.5", 180, tax_category="home_loan_self_occupied", **kw)


def rows(loan):  # type: ignore[no-untyped-def]
    return LoanSimulator().simulate(loan.simulator_state, [], "tenure").rows


def test_old_regime_within_limit_is_nominal_times_one_minus_marginal() -> None:
    loan = home()
    ctx = tx.context(loan, tax_old())
    assert ctx.status == "applied"
    assert tx.effective_rate(loan, ctx, rows(loan)) == D("0.059500")


def test_interest_above_the_limit_gets_no_marginal_benefit() -> None:
    loan = make_loan("h", "6000000", "8.5", 240, tax_category="home_loan_self_occupied")
    ctx = tx.context(loan, tax_old())
    assert tx.effective_rate(loan, ctx, rows(loan)) == D("0.085")


def test_new_regime_equals_nominal_and_says_so() -> None:
    loan = home()
    ctx = tx.context(loan, tax_old(regime="new"))
    assert (ctx.status, ctx.note) == ("not_applicable", tx.NEW_REGIME)
    assert tx.effective_rate(loan, ctx, rows(loan)) == loan.nominal_rate
    assert tx.benefit(rows(loan), ctx) == 0


def test_unknown_marginal_rate_or_person_applies_nothing() -> None:
    loan = home()
    assert tx.context(loan, tax_old(marginal=None)).note == tx.UNKNOWN_RATE
    assert tx.context(loan, Tax()).status == "unknown"


def test_unknown_share_and_missing_limit_are_unknown() -> None:
    assert tx.context(home(share=None), tax_old()).note == tx.UNKNOWN_SHARE
    no_limit = Tax((TaxPerson(PERSON, "old", D("0.3")),), ())
    assert tx.context(home(), no_limit).note == tx.UNKNOWN_LIMIT


def test_non_qualifying_loan_is_not_applicable() -> None:
    assert tx.context(make_loan("p", "100000", "12", 12), tax_old()).status == "not_applicable"
    card = make_loan(
        "c", "100000", "12", 12, kind="card_emi", tax_category="home_loan_self_occupied"
    )
    assert tx.context(card, tax_old()).status == "not_applicable"


def test_benefit_is_per_financial_year_and_capped_by_the_limit() -> None:
    loan = home()
    ctx = tx.context(
        loan,
        Tax(
            (TaxPerson(PERSON, "old", D("0.3")),),
            (TaxLimit("home_loan_self_occupied", "old", D("100000")),),
        ),
    )
    r = rows(loan)
    first_year = [x for x in r if tx.fy_of(x.due_date) == 2026]
    assert tx.benefit(first_year, ctx) == D("0.3") * min(
        sum(x.interest for x in first_year), D(100000)
    )
    assert tx.fy_of(dt.date(2027, 3, 31)) == 2026 and tx.fy_of(dt.date(2027, 4, 1)) == 2027
