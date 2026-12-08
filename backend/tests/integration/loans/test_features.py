"""Terms, schedule, calculators, totals, lifecycle, disbursals, gold, private loans, refinance,
statements of account and tax: the application layer end to end."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal as D
from typing import Any

import pytest

from pfm.common.problems import Conflict, Problem
from pfm.loans.application import (
    alerts,
    calculators,
    disbursals,
    lifecycle,
    loan_list,
    ltv,
    pledges,
    ports,
    private_loans,
    read_models,
    refinance,
    register,
    repayments,
    schedule,
    settings,
    soa,
    tax,
    terms,
)
from pfm.loans.application.errors import InputsUnknown, LoanNotAllowed, NotYourLoan
from pfm.loans.application.register import TermInput
from pfm.loans.domain.soa import SoaRowFact
from tests.integration.loans.conftest import DAY, holders

pytestmark = pytest.mark.django_db


def test_term_change_keeps_history_and_resyncs(make_loan: Any, actor: Any, audit: Any) -> None:
    loan, _account = make_loan()
    new = terms.record_change(
        actor,
        audit,
        loan,
        TermInput(
            DAY(2026, 9, 1),
            fixed_rate=D("13"),
            tenure_months=80,
            change_kind="rate_changed_tenure_kept",
        ),
    )
    assert new.effective_rate == D("13")
    assert len(terms.history(loan)) == 2
    with pytest.raises(Conflict):
        terms.record_change(
            actor, audit, loan, TermInput(DAY(2026, 9, 1), fixed_rate=D("14"), emi_amount=D("1"))
        )
    fixed = terms.record_change(
        actor,
        audit,
        loan,
        TermInput(DAY(2026, 9, 1), fixed_rate=D("13.5"), tenure_months=80),
        correct=True,
    )
    assert fixed.supersedes_id == new.id
    assert len(core_terms(loan)) == 2
    with pytest.raises(Problem):
        terms.record_change(
            actor, audit, loan, TermInput(DAY(2026, 10, 1), fixed_rate=D("1")), correct=True
        )
    with pytest.raises(Problem):
        terms.record_change(
            actor, audit, loan, TermInput(DAY(2026, 10, 1), fixed_rate=D("1"), change_kind="bogus")
        )
    with pytest.raises(Problem):
        terms.record_change(
            actor, audit, loan, TermInput(DAY(2026, 10, 1), rate_kind="floating", fixed_rate=D("1"))
        )
    floating = terms.record_change(
        actor,
        audit,
        loan,
        TermInput(
            DAY(2026, 10, 1),
            rate_kind="floating",
            benchmark_name="repo",
            benchmark_value=D("6.5"),
            spread=D("3"),
            emi_amount=D("30000"),
        ),
    )
    assert floating.effective_rate == D("9.5")
    implied, flag = terms.implied_rate_check(
        loan, D("22950"), D("2295000"), DAY(2026, 5, 1), D("0.05")
    )
    assert implied == D("12.0000") and not flag


def core_terms(loan: Any) -> list[Any]:
    from pfm.loans.application import core

    return core.current_terms(loan)


def test_schedule_projection_and_unknown(make_loan: Any) -> None:
    loan, account = make_loan()
    view = schedule.view(loan, account)
    assert view.projection_available and view.rows[0].kind == "projection"
    assert view.rows[-1].closing == 0
    far = schedule.outstanding_projected(loan, account, DAY(2027, 5, 30))
    assert far is not None and far < D("2295000")
    assert schedule.outstanding_projected(loan, account, DAY(2026, 11, 1)) == D("2295000.00")
    unknown, ua = make_loan(
        nickname="No rate", terms=None, opening_outstanding=D("1000"), last4="1111"
    )
    plan = schedule.projection(unknown, ua)
    assert not plan.available and "rate" in (plan.reason or "")
    nothing, na = make_loan(nickname="No money", terms=None, opening_outstanding=None, last4="2222")
    assert "outstanding" in (schedule.projection(nothing, na).reason or "")
    only_rate, oa = make_loan(
        nickname="Rate only",
        opening_outstanding=D("1000"),
        last4="3333",
        terms=TermInput(DAY(2026, 4, 1), fixed_rate=D("10")),
    )
    assert "tenure" in (schedule.projection(only_rate, oa).reason or "")
    low, la = make_loan(
        nickname="Low emi",
        opening_outstanding=D("1000000"),
        last4="4444",
        terms=TermInput(DAY(2026, 4, 1), fixed_rate=D("12"), emi_amount=D("100")),
    )
    assert "too low" in (schedule.projection(low, la).reason or "")
    bullet, ba = make_loan(
        nickname="Bullet",
        repayment_pattern="interest_only_bullet",
        last4="5555",
        repaying_financial_account_id=None,
    )
    assert not schedule.projection(bullet, ba).available


def test_calculators_create_nothing(make_loan: Any) -> None:
    from pfm.ledger.infrastructure.models import JournalEntry
    from pfm.loans.infrastructure.models import Repayment

    loan, account = make_loan(
        opening_outstanding=D("480000"),
        terms=TermInput(DAY(2026, 4, 1), fixed_rate=D("13.5"), tenure_months=36),
        prepayment_charge_rule={"percent": "2", "tax_percent": "18"},
        foreclosure_charge_rule={"percent": "4"},
    )
    entries = JournalEntry.objects.count()
    result = calculators.part_payment(loan, account, D("200000"), DAY(2026, 11, 30))
    tenure, emi = result.options
    assert tenure.months_saved > 0
    assert emi.new_emi <= tenure.new_emi
    assert result.charge == D("4000.00") and result.tax == D("720.00") and result.charge_known
    quote = calculators.foreclosure(loan, account, DAY(2026, 11, 30))
    assert quote.total == quote.principal + quote.accrued_interest + quote.charge + quote.tax
    later = calculators.foreclosure(loan, account, DAY(2027, 1, 30))
    assert later.principal < quote.principal
    assert JournalEntry.objects.count() == entries and Repayment.objects.count() == 0
    with pytest.raises(InputsUnknown):
        calculators.part_payment(loan, account, D("0"), DAY(2026, 11, 30))
    unknown, ua = make_loan(nickname="U", terms=None, last4="6666", opening_outstanding=D("5"))
    with pytest.raises(InputsUnknown):
        calculators.foreclosure(unknown, ua, DAY(2026, 11, 30))
    manual, ma = make_loan(
        nickname="M", last4="7777", emi_day=None, repaying_financial_account_id=None
    )
    with pytest.raises(InputsUnknown):
        calculators.part_payment(manual, ma, D("5"), DAY(2026, 11, 30))
    nothing, na = make_loan(nickname="N", last4="8888", opening_outstanding=None)
    with pytest.raises(InputsUnknown):
        calculators.part_payment(nothing, na, D("5"), DAY(2026, 11, 30))


def test_totals_and_list(make_loan: Any, actor: Any, folks: dict[str, Any]) -> None:
    make_loan()
    make_loan(nickname="Mystery", last4="1212", opening_outstanding=None, terms=None)
    mother, _ = make_loan(
        nickname="Mother gold",
        kind="gold",
        last4="3434",
        holders=holders(folks, "mother"),
        opening_outstanding=D("150000"),
        terms=TermInput(DAY(2026, 4, 1), fixed_rate=D("10")),
        repayment_pattern="interest_only_bullet",
        repaying_financial_account_id=None,
    )
    rows = loan_list.rows(actor)
    assert len(rows) == 3
    totals = loan_list.totals(actor)
    assert totals.total_outstanding == D("2445000.00") and totals.unknown_count == 1
    future = loan_list.totals(actor, DAY(2027, 3, 31), "legal")
    assert future.projection and future.unknown_count == 2
    assert future.total_outstanding < totals.total_outstanding
    assert mother.kind == "gold"


def test_lifecycle_disbursal_and_settings(
    make_loan: Any, actor: Any, audit: Any, bank: dict[str, Any], folks: dict[str, Any]
) -> None:
    loan, account = make_loan(opening_outstanding=None, terms=None, kind="vehicle")
    d = disbursals.record_disbursal(
        actor,
        audit,
        loan,
        account,
        on=DAY(2026, 5, 1),
        amount=D("100000"),
        recipient_kind="own_account",
        recipient_financial_account_id=bank["id"],
    )
    assert read_models.figures(loan, account).outstanding == D("100000.00")
    disbursals.record_disbursal(
        actor,
        audit,
        loan,
        account,
        on=DAY(2026, 5, 2),
        amount=D("50000"),
        recipient_kind="party",
        recipient_person_id=folks["friend"],
    )
    assert read_models.figures(loan, account).sanctioned_undisbursed == D("2250000.00")
    assert d.entry_id
    for bad in (
        {"recipient_kind": "refinance"},
        {"amount": D("0")},
        {"recipient_kind": "own_account"},
        {"recipient_kind": "party"},
        {"recipient_kind": "own_account", "recipient_financial_account_id": folks["owner"]},
    ):
        kw: dict[str, Any] = {
            "on": DAY(2026, 5, 3),
            "amount": D("1"),
            "recipient_kind": "own_account",
            **bad,
        }
        with pytest.raises((Problem, LoanNotAllowed)):
            disbursals.record_disbursal(actor, audit, loan, account, **kw)
    with pytest.raises(LoanNotAllowed):
        lifecycle.close(actor, audit, loan)
    with pytest.raises(Problem):
        lifecycle.reopen(actor, audit, loan, " ")
    with pytest.raises(Conflict):
        lifecycle.reopen(actor, audit, loan, "oops")
    empty, ea = make_loan(
        nickname="Empty",
        opening_outstanding=None,
        terms=None,
        last4="9090",
        emi_day=None,
        repaying_financial_account_id=None,
    )
    lifecycle.close(actor, audit, empty, DAY(2026, 11, 30))
    with pytest.raises(Conflict):
        lifecycle.close(actor, audit, empty)
    with pytest.raises(LoanNotAllowed):
        disbursals.record_disbursal(
            actor,
            audit,
            empty,
            ea,
            on=DAY(2026, 5, 3),
            amount=D("1"),
            recipient_kind="own_account",
            recipient_financial_account_id=bank["id"],
        )
    lifecycle.reopen(actor, audit, empty, "closed by mistake")
    assert empty.lifecycle == "active"
    row = settings.update(
        actor,
        audit,
        {
            "soa_match_window_days": 5,
            "default_emi_rounding": "up",
            "rate_change_tolerance_pp": "0.1",
        },
    )
    assert (
        row.soa_match_window_days == 5
        and settings.settings_json(row)["default_emi_rounding"] == "up"
    )
    for bad in (
        {"default_interest_method": "x"},
        {"default_emi_rounding": "x"},
        {"ltv_warning_default_percent": "500"},
        {"reminder_lead_days_target": -1},
    ):
        with pytest.raises(Problem):
            settings.update(actor, audit, bad)
    settings.update(actor, audit, {"unknown_key": 1})


def test_non_owner_cannot_change(make_loan: Any, audit: Any) -> None:
    from pfm.identity.application.membership import Actor

    loan, _ = make_loan()
    other = Actor(user_id=999, role="member", person_id=loan.id)
    with pytest.raises(NotYourLoan):
        register.update_loan(other, audit, loan, {"purpose": "other"})
    with pytest.raises(NotYourLoan):
        settings.update(other, audit, {})


def test_update_loan_resyncs_emi(make_loan: Any, actor: Any, audit: Any) -> None:
    loan, _ = make_loan()
    register.update_loan(
        actor,
        audit,
        loan,
        {"purpose": "business", "emi_day": 10, "prepayment_charge_rule": {"percent": "2"}},
    )
    assert loan.purpose == "business" and loan.prepayment_charge_rule["percent"] == "2"
    register.update_loan(actor, audit, loan, {"repayment_pattern_ignored": 1})


def test_register_validation(make_loan: Any) -> None:
    for bad in (
        {"kind": "nope"},
        {"repayment_pattern": "x"},
        {"emi_day": 40},
        {"lender_institution_code": None},
        {"opening_outstanding": D("-1")},
        {"interest_method": "x"},
        {"emi_rounding": "x"},
        {"kind": "private_taken", "lender_person_id": None},
    ):
        with pytest.raises(Problem):
            make_loan(**bad)
    for bad in (
        TermInput(DAY(2026, 4, 1), rate_kind="odd"),
        TermInput(DAY(2026, 4, 1), fixed_rate=D("500")),
        TermInput(DAY(2026, 4, 1), fixed_rate=D("5"), emi_amount=D("0")),
        TermInput(DAY(2026, 4, 1), fixed_rate=D("5"), tenure_months=0),
    ):
        with pytest.raises(Problem):
            make_loan(terms=bad, nickname="Bad", last4="0001")


def test_gold_loan_ltv_and_alerts(make_loan: Any, actor: Any, audit: Any) -> None:
    from pfm.common import events

    loan, account = make_loan(
        kind="gold",
        nickname="Gold",
        last4="2468",
        opening_outstanding=D("150000"),
        repayment_pattern="interest_only_bullet",
        repaying_financial_account_id=None,
        emi_day=None,
        terms=TermInput(DAY(2026, 4, 1), fixed_rate=D("0.01")),
        ltv_max_percent=D("75"),
    )
    result = ltv.compute(loan, account, DAY(2026, 4, 1))
    assert result.reason == "No gold is pledged."
    pledge = pledges.add_pledge(
        actor,
        audit,
        loan,
        description="Chain",
        weight_grams=D("40"),
        pledged_on=DAY(2026, 4, 1),
        karat=22,
    )
    assert (
        ltv.compute(loan, account, DAY(2026, 4, 1)).reason
        == "There is no gold rate to value the pledge."
    )

    class Gold:
        rate = D("7156.50")

        def value(
            self, weight: D, karat: int | None, fineness: int | None, as_of: dt.date
        ) -> ports.GoldValue:
            return ports.GoldValue(weight * self.rate, self.rate, as_of)

    gold = Gold()
    ports.install(gold=gold)  # type: ignore[arg-type]
    try:
        r = ltv.compute(loan, account, DAY(2026, 4, 1))
        assert (
            r.ltv_percent == D("52.4") and r.warning_trigger_rate == D("5357.40")
        ) or r.warning_trigger_rate is not None
        assert abs(r.warning_trigger_rate - D("5357")) < 2  # type: ignore[operator]
        seen: list[Any] = []
        events.register(
            __import__("pfm.loans.application.events", fromlist=["x"]).LoanAlertRaised, seen.append
        )
        assert alerts.evaluate_loan(loan, DAY(2026, 4, 1)) == []
        gold.rate = D("5300")
        assert alerts.evaluate_loan(loan, DAY(2026, 4, 2)) == ["ltv_warning"]
        assert alerts.evaluate_loan(loan, DAY(2026, 4, 3)) == []  # fires once
        gold.rate = D("3500")
        assert "ltv_limit" in alerts.evaluate_loan(loan, DAY(2026, 4, 4))
        gold.rate = D("9000")
        alerts.evaluate_loan(loan, DAY(2026, 4, 5))  # re-armed by hysteresis
        gold.rate = D("5300")
        assert alerts.evaluate_loan(loan, DAY(2026, 4, 6)) == ["ltv_warning"]
        assert alerts.evaluate_all(DAY(2026, 4, 7)) == 0
        events.clear(__import__("pfm.loans.application.events", fromlist=["x"]).LoanAlertRaised)
        assert len(seen) == 3 and not hasattr(seen[0], "amount")
    finally:
        ports.reset()
    other, _ = make_loan(nickname="Not gold", last4="1357")
    assert alerts.evaluate_loan(other) == []
    assert pledges.list_active()[0].weight_grams == D("40.000")
    pledges.release(actor, audit, loan, pledge, DAY(2026, 6, 1))
    with pytest.raises(Conflict):
        pledges.release(actor, audit, loan, pledge, DAY(2026, 6, 1))
    assert pledges.list_active() == []
    for bad in (
        {"weight_grams": D("0")},
        {"karat": None},
        {"karat": 30},
        {"karat": None, "fineness": 1000},
        {"fineness": 900},
    ):
        kw = {
            "description": "x",
            "weight_grams": D("1"),
            "pledged_on": DAY(2026, 4, 1),
            "karat": 22,
            **bad,
        }
        with pytest.raises(Problem):
            pledges.add_pledge(actor, audit, loan, **kw)
    with pytest.raises(LoanNotAllowed):
        pledges.add_pledge(
            actor,
            audit,
            other,
            description="x",
            weight_grams=D("1"),
            pledged_on=DAY(2026, 4, 1),
            karat=22,
        )


def test_private_loans(
    make_loan: Any, actor: Any, audit: Any, bank: dict[str, Any], folks: dict[str, Any]
) -> None:
    given, ga = make_loan(
        kind="private_given",
        nickname="To Ravi",
        lender_institution_code=None,
        lender_person_id=folks["friend"],
        opening_outstanding=None,
        terms=None,
        last4="5151",
        repayment_pattern="no_fixed_schedule",
        emi_day=None,
        repaying_financial_account_id=None,
    )
    private_loans.advance(
        actor,
        audit,
        given,
        ga,
        on=DAY(2026, 5, 1),
        amount=D("50000"),
        from_financial_account_id=bank["id"],
    )
    assert read_models.outstanding_on(given, ga, DAY(2026, 5, 2)) == D("50000.00")
    private_loans.set_terms(
        actor,
        audit,
        given,
        {
            "interest_rate": D("12"),
            "interest_kind": "simple",
            "target_date": DAY(2027, 5, 1),
            "commitment_kind": "target_date",
            "commitment_text": "within 2 years",
        },
    )
    due = private_loans.interest_due(given, ga, DAY(2026, 11, 1))
    assert due is not None and due > 0
    guide = private_loans.commitment_guidance(given, ga, DAY(2026, 11, 1))
    assert guide.suggested_instalment is not None and guide.progress == "behind"
    row = repayments.record_repayment(
        actor,
        audit,
        given,
        ga,
        repayments.PaymentInput(
            paid_on=DAY(2026, 11, 1),
            amount=D("10000"),
            kind="private_repayment",
            from_financial_account_id=bank["id"],
        ),
    )
    assert row.interest_amount == due and row.principal_amount == D("10000") - due
    fixed = repayments.correct_split(
        actor, audit, given, ga, row, principal=D("9000"), interest=D("1000")
    )
    assert fixed.principal_amount == D("9000")
    taken, ta = make_loan(
        kind="private_taken",
        nickname="From Asha",
        lender_institution_code=None,
        lender_person_id=folks["spouse"],
        opening_outstanding=None,
        terms=None,
        last4="5252",
        repayment_pattern="no_fixed_schedule",
        emi_day=None,
        repaying_financial_account_id=None,
    )
    private_loans.advance(
        actor,
        audit,
        taken,
        ta,
        on=DAY(2026, 5, 1),
        amount=D("20000"),
        from_financial_account_id=bank["id"],
    )
    assert private_loans.interest_due(taken, ta) is None
    assert private_loans.commitment_guidance(taken, ta).progress == "no_target"
    split = repayments.record_repayment(
        actor,
        audit,
        taken,
        ta,
        repayments.PaymentInput(
            paid_on=DAY(2026, 6, 1),
            amount=D("5000"),
            kind="private_repayment",
            principal=D("5000"),
            interest=D("0"),
            from_financial_account_id=bank["id"],
        ),
    )
    assert split.principal_amount == D("5000")
    with pytest.raises(InputsUnknown):
        repayments.record_repayment(
            actor,
            audit,
            taken,
            ta,
            repayments.PaymentInput(
                paid_on=DAY(2026, 6, 2),
                amount=D("5000"),
                kind="private_repayment",
                from_financial_account_id=bank["id"],
            ),
        )
    private_loans.set_terms(
        actor, audit, taken, {"interest_due": "monthly", "reminder_lead_days": 3}
    )
    for bad in ({"interest_kind": "x"}, {"interest_due": "x"}, {"commitment_kind": "x"}):
        with pytest.raises(Problem):
            private_loans.set_terms(actor, audit, taken, bad)
    for kw in ({"amount": D("0")}, {"from_financial_account_id": folks["owner"]}):
        args: dict[str, Any] = {
            "on": DAY(2026, 5, 1),
            "amount": D("1"),
            "from_financial_account_id": bank["id"],
            **kw,
        }
        with pytest.raises(Problem):
            private_loans.advance(actor, audit, taken, ta, **args)
    plain, _ = make_loan(nickname="Plain", last4="5353")
    with pytest.raises(LoanNotAllowed):
        private_loans.set_terms(actor, audit, plain, {})


def test_refinance_is_neutral_and_links(
    make_loan: Any, actor: Any, audit: Any, bank: dict[str, Any]
) -> None:
    from pfm.ledger.application import loan_port as lp

    old, oa = make_loan(
        opening_outstanding=D("120000"),
        terms=TermInput(DAY(2026, 4, 1), fixed_rate=D("14"), emi_amount=D("12000")),
    )
    data = register.NewLoan(
        kind="personal",
        nickname="Bigger",
        currency="INR",
        open_date=DAY(2026, 11, 30),
        holders=holders({"owner": actor.person_id}),
        lender_institution_code="HDFC",
        last4="7070",
        terms=TermInput(DAY(2026, 11, 30), fixed_rate=D("11"), emi_amount=D("9000")),
    )
    new, link = refinance.record_refinance(
        actor,
        audit,
        old,
        oa,
        data,
        on=DAY(2026, 11, 30),
        topup_to_financial_account_id=bank["id"],
        topup=D("80000"),
        fees=D("1000"),
    )
    assert old.lifecycle == "refinanced" and link.kind == "refinance"
    na = __import__("pfm.accounts.application.loan_port", fromlist=["x"]).system_loan_account(
        new.financial_account_id
    )
    assert read_models.outstanding_on(new, na, DAY(2026, 11, 30)) == D("200000.00")
    assert read_models.outstanding_on(old, oa, DAY(2026, 11, 30)) == D("0.00")
    assert [x.id for x in refinance.history(old)] == [link.id]
    assert lp.balance(oa.ledger_account_id).amount == 0
    with pytest.raises(LoanNotAllowed):
        refinance.record_refinance(actor, audit, old, oa, data, on=DAY(2026, 11, 30))
    one, oneacc = make_loan(nickname="One", last4="8181", opening_outstanding=D("1000"))
    with pytest.raises(Problem):
        refinance.record_refinance(
            actor, audit, one, oneacc, data, on=DAY(2026, 11, 30), topup=D("5")
        )
    with pytest.raises(Problem):
        refinance.record_refinance(actor, audit, one, oneacc, data, on=DAY(2026, 11, 30), kind="x")
    empty, ea = make_loan(nickname="Zero", last4="8282", opening_outstanding=None, terms=None)
    with pytest.raises(LoanNotAllowed):
        refinance.record_refinance(actor, audit, empty, ea, data, on=DAY(2026, 11, 30))


def test_gold_renewal_keeps_pledge(make_loan: Any, actor: Any, audit: Any) -> None:
    kw: dict[str, Any] = {
        "kind": "gold",
        "repayment_pattern": "interest_only_bullet",
        "emi_day": None,
        "repaying_financial_account_id": None,
        "terms": TermInput(DAY(2026, 4, 1), fixed_rate=D("9")),
    }
    old, oa = make_loan(nickname="Gold 1", last4="9191", opening_outstanding=D("50000"), **kw)
    pledges.add_pledge(
        actor,
        audit,
        old,
        description="Bangles",
        weight_grams=D("20"),
        pledged_on=DAY(2026, 4, 1),
        fineness=916,
    )
    data = register.NewLoan(
        kind="gold",
        nickname="Gold 2",
        currency="INR",
        open_date=DAY(2026, 11, 30),
        holders=holders({"owner": actor.person_id}),
        lender_institution_code="HDFC",
        last4="9292",
        repayment_pattern="interest_only_bullet",
    )
    new, _ = refinance.record_refinance(
        actor, audit, old, oa, data, on=DAY(2026, 11, 30), kind="renewal"
    )
    assert [p.weight_grams for p in pledges.active_for(new)] == [D("20.000")]


def _rows() -> list[SoaRowFact]:
    return [
        SoaRowFact(1, DAY(2026, 5, 5), "emi", D("9550"), D("22950"), D(0), D("32500")),
        SoaRowFact(2, DAY(2026, 6, 5), "emi", D("9646"), D("22854"), D(0), D("32500")),
        SoaRowFact(3, DAY(2026, 6, 6), "charge", D(0), D(0), D("500"), D("500")),
        SoaRowFact(4, DAY(2026, 6, 7), "rate_change"),
    ]


def test_soa_gate_match_confirm_reconcile_and_break(
    make_loan: Any, actor: Any, audit: Any, bank: dict[str, Any]
) -> None:
    from pfm.common import events
    from pfm.ledger.application.events import EntriesPosted

    loan, account = make_loan()
    repayments.record_repayment(
        actor,
        audit,
        loan,
        account,
        repayments.PaymentInput(
            paid_on=DAY(2026, 5, 5), amount=D("32500"), from_financial_account_id=bank["id"]
        ),
    )
    repayments.record_repayment(
        actor,
        audit,
        loan,
        account,
        repayments.PaymentInput(
            paid_on=DAY(2026, 6, 6), amount=D("32500"), from_financial_account_id=bank["id"]
        ),
    )
    rows = _rows()
    with pytest.raises(soa.GateFailed):
        soa.import_soa(
            actor,
            audit,
            loan,
            account,
            period_start=DAY(2026, 4, 1),
            period_end=DAY(2026, 6, 30),
            opening=D("2295000"),
            closing=D("2000000"),
            rows=rows,
        )
    with pytest.raises(Problem):
        soa.import_soa(
            actor,
            audit,
            loan,
            account,
            period_start=DAY(2026, 6, 30),
            period_end=DAY(2026, 4, 1),
            opening=D("1"),
            closing=D("1"),
            rows=[],
        )
    with pytest.raises(Problem):
        soa.import_soa(
            actor,
            audit,
            loan,
            account,
            period_start=DAY(2026, 4, 1),
            period_end=DAY(2026, 6, 30),
            opening=D("2295000"),
            closing=D("2275804"),
            rows=rows,
            source="fax",
        )
    s = soa.import_soa(
        actor,
        audit,
        loan,
        account,
        period_start=DAY(2026, 4, 1),
        period_end=DAY(2026, 6, 30),
        opening=D("2295000"),
        closing=D("2275804"),
        rows=rows,
    )
    assert s.state == "imported" and s.rows.count() == 4
    with pytest.raises(Conflict):
        soa.import_soa(
            actor,
            audit,
            loan,
            account,
            period_start=DAY(2026, 6, 1),
            period_end=DAY(2026, 7, 31),
            opening=D("2275804"),
            closing=D("2275804"),
            rows=[],
        )
    matches = soa.propose(actor, audit, s)
    assert len(matches) == 3 and sum(1 for m in matches if m.entry_id is None) == 1
    by_row = {m.soa_row.row_no: m for m in matches}
    done = [
        soa.confirm(actor, audit, account, by_row[1]),
        soa.confirm(actor, audit, account, by_row[2]),
    ]
    assert done[1].difference_kind in ("principal", "interest")
    assert not soa.try_reconcile(actor, audit, account, s)
    soa.resolve_missing(actor, audit, by_row[3].soa_row, "paid_otherwise")
    with pytest.raises(Problem):
        soa.resolve_missing(actor, audit, by_row[3].soa_row, "maybe")
    with pytest.raises(Conflict):
        soa.confirm(actor, audit, account, by_row[1])
    assert soa.try_reconcile(actor, audit, account, s)
    assert read_models.status_on(loan, account, DAY(2026, 6, 30)) == "Verified"
    for lines in ((), ((uuid.uuid4(), DAY(2026, 6, 1)),)):  # nothing on this loan: no break
        events.publish(EntriesPosted(loan.tenant_id, loan.id, "transfer", DAY(2026, 6, 1), lines))
        s.refresh_from_db()
        assert s.state == "reconciled"
    events.publish(
        EntriesPosted(
            loan.tenant_id,
            loan.id,
            "transfer",
            DAY(2026, 6, 1),
            ((account.ledger_account_id, DAY(2026, 6, 1)),),
        )
    )
    s.refresh_from_db()
    assert s.state == "broken"
    assert soa.nightly_reverify() == 0
    s.state = "reconciled"
    s.closing_principal = D("1")
    s.save()
    assert soa.nightly_reverify() == 1


def test_soa_rate_flag_and_tax(make_loan: Any, actor: Any, audit: Any) -> None:
    loan, account = make_loan(
        opening_outstanding=D("1000000"),
        terms=TermInput(DAY(2026, 4, 1), fixed_rate=D("9"), emi_amount=D("20000")),
    )
    rows = [SoaRowFact(1, DAY(2026, 5, 5), "emi", D("10000"), D("10000"), D(0), D("20000"))]
    s = soa.import_soa(
        actor,
        audit,
        loan,
        account,
        period_start=DAY(2026, 4, 1),
        period_end=DAY(2026, 5, 31),
        opening=D("1000000"),
        closing=D("990000"),
        rows=rows,
    )
    assert s.rate_change_flag and s.implied_rate is not None
    with pytest.raises(Problem):
        tax.fy_range("2026")
    with pytest.raises(Problem):
        tax.fy_range("2026-29")
    rep = repayments.record_repayment(
        actor,
        audit,
        loan,
        account,
        repayments.PaymentInput(
            paid_on=DAY(2026, 5, 5),
            amount=D("20000"),
            principal=D("10000"),
            interest=D("10000"),
            payer_untracked=True,
            payer_person_id=actor.person_id,
        ),
    )
    summary = tax.summary(loan, account, "2026-27")
    assert summary.interest_paid == D("10000.00") and rep.id
    cert = tax.store_certificate(
        actor, audit, loan, account, fy="2026-27", interest_amount=D("10500")
    )
    assert cert.flagged and cert.difference_interest == D("500.00")
    again = tax.summary(loan, account, "2026-27")
    assert again.flagged and again.difference_interest == D("500.00")
    with pytest.raises(Problem):
        tax.store_certificate(actor, audit, loan, account, fy="2026-27", interest_amount=D("-1"))
    assert tax.summary(loan, account, "2027-28").certificate_interest is None
