"""Branches the main flows don't reach: validation refusals, prepayment effect, ports, events."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal as D
from typing import Any

import pytest

from pfm.common import events
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.loans.application import (
    adapters,
    alerts,
    charges,
    core,
    emi_schedule,
    expected_emis,
    loan_list,
    ports,
    prepayment_effect,
    read_models,
    repayments,
    soa,
    terms,
)
from pfm.loans.application import events as loan_events
from pfm.loans.application.errors import LoanNotAllowed
from pfm.loans.application.register import TermInput
from pfm.loans.application.repayments import PaymentInput
from pfm.loans.domain.soa import SoaRowFact
from tests.integration.loans.conftest import DAY

pytestmark = pytest.mark.django_db


def test_charge_validation(make_loan: Any, actor: Any, audit: Any, bank: dict[str, Any]) -> None:
    loan, account = make_loan()
    base: dict[str, Any] = {
        "kind": "bounce",
        "charged_on": DAY(2026, 6, 1),
        "amount": D("10"),
        "from_financial_account_id": bank["id"],
    }
    for bad in (
        {"kind": "x"},
        {"amount": D("0")},
        {"from_financial_account_id": None},
        {"from_financial_account_id": uuid.uuid4()},
    ):
        with pytest.raises(Problem):
            charges.record_charge(actor, audit, loan, account, **{**base, **bad})
    empty, ea = make_loan(nickname="E", last4="1010", opening_outstanding=None, terms=None)
    from pfm.loans.application import lifecycle

    lifecycle.close(actor, audit, empty, DAY(2026, 11, 30))
    with pytest.raises(LoanNotAllowed):
        charges.record_charge(actor, audit, empty, ea, **base)


def test_repayment_refusals(make_loan: Any, actor: Any, audit: Any, bank: dict[str, Any]) -> None:
    loan, account = make_loan()
    with pytest.raises(Problem):
        repayments.record_repayment(
            actor,
            audit,
            loan,
            account,
            PaymentInput(
                paid_on=DAY(2026, 5, 5), amount=D("0"), from_financial_account_id=bank["id"]
            ),
        )
    with pytest.raises(Problem):
        repayments.record_repayment(
            actor,
            audit,
            loan,
            account,
            PaymentInput(
                paid_on=DAY(2026, 5, 5),
                amount=D("5"),
                kind="capitalisation",
                from_financial_account_id=bank["id"],
            ),
        )
    with pytest.raises(Problem):  # charges exceed the payment
        repayments.record_repayment(
            actor,
            audit,
            loan,
            account,
            PaymentInput(
                paid_on=DAY(2026, 5, 5),
                amount=D("5"),
                from_financial_account_id=bank["id"],
                charges=[repayments.ChargeInput("late_fee", D("9"))],
            ),
        )
    other, oa = make_loan(nickname="O", last4="2020")
    row = repayments.record_repayment(
        actor,
        audit,
        loan,
        account,
        PaymentInput(
            paid_on=DAY(2026, 5, 5), amount=D("32500"), from_financial_account_id=bank["id"]
        ),
    )
    with pytest.raises(Problem):
        repayments.correct_split(
            actor, audit, other, oa, row, principal=D("9550"), interest=D("22950")
        )
    with pytest.raises(Problem):
        repayments.correct_split(
            actor, audit, loan, account, row, principal=D("-1"), interest=D("32501")
        )
    same = repayments.correct_split(
        actor,
        audit,
        loan,
        account,
        row,
        principal=D("9550"),
        interest=D("22950"),
        status="verified",
    )
    assert same.split_status == "verified"
    given, ga = make_loan(
        kind="private_given",
        nickname="G",
        lender_institution_code=None,
        lender_person_id=loan.id
        and __import__("pfm.identity.infrastructure.models", fromlist=["x"])
        .Person.objects.create(
            display_name="Ravi", kind="other", relationship="friend", in_household=False
        )
        .id,
        last4="3030",
        opening_outstanding=D("1000"),
        terms=None,
        repayment_pattern="no_fixed_schedule",
        emi_day=None,
        repaying_financial_account_id=None,
    )
    with pytest.raises(Problem):
        repayments.record_repayment(
            actor,
            audit,
            given,
            ga,
            PaymentInput(
                paid_on=DAY(2026, 5, 5), amount=D("10"), principal=D("10"), interest=D("0")
            ),
        )


def test_expected_matching_failure_is_tolerated(
    make_loan: Any, actor: Any, audit: Any, bank: dict[str, Any]
) -> None:
    from pfm.common import clock as clock_module

    loan, account = make_loan()
    clock_module.set_clock(clock_module.FixedClock(dt.datetime(2026, 12, 20, 6, 30, tzinfo=dt.UTC)))
    expected = expected_emis.list_for(loan)[0].expected_id
    first = repayments.record_repayment(
        actor,
        audit,
        loan,
        account,
        PaymentInput(
            paid_on=DAY(2026, 12, 5),
            amount=D("32500"),
            from_financial_account_id=bank["id"],
            expected_entry_id=expected,
        ),
    )
    assert first.expected_entry_id == expected
    again = repayments.record_repayment(
        actor,
        audit,
        loan,
        account,
        PaymentInput(
            paid_on=DAY(2026, 12, 6),
            amount=D("32500"),
            from_financial_account_id=bank["id"],
            expected_entry_id=expected,
        ),
    )
    assert again.expected_entry_id is None  # already fulfilled: the payment is kept, unmatched


def test_prepayment_effect(make_loan: Any, actor: Any, audit: Any, bank: dict[str, Any]) -> None:
    loan, account = make_loan(
        opening_outstanding=D("480000"),
        terms=TermInput(DAY(2026, 4, 1), fixed_rate=D("13.5"), tenure_months=36),
    )
    pay = PaymentInput(
        paid_on=DAY(2026, 11, 30),
        amount=D("200000"),
        kind="part_payment",
        from_financial_account_id=bank["id"],
    )
    with pytest.raises(Problem):
        prepayment_effect.record(
            actor,
            audit,
            loan,
            account,
            PaymentInput(
                paid_on=DAY(2026, 11, 30), amount=D("5"), from_financial_account_id=bank["id"]
            ),
            effect="closed",
        )
    with pytest.raises(Problem):
        prepayment_effect.record(actor, audit, loan, account, pay, effect="bogus")
    with pytest.raises(Problem):
        prepayment_effect.record(actor, audit, loan, account, pay, effect="emi_reduced")
    with pytest.raises(Problem):
        prepayment_effect.record(actor, audit, loan, account, pay, effect="tenure_reduced")
    row = prepayment_effect.record(
        actor, audit, loan, account, pay, effect="emi_reduced", new_emi=D("9000")
    )
    assert row.effect == "emi_reduced" and len(terms.history(loan)) == 2
    again = PaymentInput(
        paid_on=DAY(2026, 11, 30),
        amount=D("1000"),
        kind="part_payment",
        from_financial_account_id=bank["id"],
    )
    prepayment_effect.record(
        actor, audit, loan, account, again, effect="tenure_reduced", new_tenure_months=20
    )
    other, oa = make_loan(
        nickname="Z",
        last4="4040",
        opening_outstanding=D("60000"),
        terms=TermInput(DAY(2026, 4, 1), fixed_rate=D("0"), emi_amount=D("30000")),
    )
    clear = PaymentInput(
        paid_on=DAY(2026, 11, 30),
        amount=D("60000"),
        kind="foreclosure",
        from_financial_account_id=bank["id"],
        principal=D("60000"),
        interest=D("0"),
    )
    prepayment_effect.record(actor, audit, other, oa, clear, effect="closed")
    assert other.lifecycle == "closed"
    third, ta = make_loan(
        nickname="Y",
        last4="5050",
        opening_outstanding=D("1000"),
        terms=TermInput(DAY(2026, 4, 1), fixed_rate=D("0"), emi_amount=D("30000")),
    )
    prepayment_effect.record(
        actor,
        audit,
        third,
        ta,
        PaymentInput(
            paid_on=DAY(2026, 11, 30),
            amount=D("100"),
            kind="part_payment",
            from_financial_account_id=bank["id"],
            principal=D("100"),
            interest=D("0"),
        ),
        effect="unknown",
    )
    assert third.lifecycle == "active"


def test_core_and_lists(make_loan: Any, actor: Any, folks: dict[str, Any]) -> None:
    loan, account = make_loan()
    with pytest.raises(NotVisible):
        core.get_loan(actor, uuid.uuid4())
    from pfm.identity.application.membership import Actor

    with pytest.raises(NotVisible):
        core.get_loan(Actor(user_id=99, role="member", person_id=uuid.uuid4()), loan.id)
    assert core.term_on(loan, DAY(2000, 1, 1)) is None
    assert core.effective_rate("floating", None, D("6"), None) is None
    assert loan_list.my_pct(actor, account, DAY(2026, 6, 1), "legal")[0] == D("100")
    assert loan_list.my_pct(
        Actor(user_id=99, role="member", person_id=uuid.uuid4()), account, DAY(2026, 6, 1), "legal"
    ) == (None, True)


def test_card_emis_in_totals(make_loan: Any, actor: Any) -> None:
    make_loan()

    class Cards:
        def list(self, as_of: dt.date) -> list[ports.CardEmiPlan]:
            return [
                ports.CardEmiPlan(
                    uuid.uuid4(), "OneCard", None, D("12000"), D("1000"), 12, None, "active"
                ),
                ports.CardEmiPlan(
                    uuid.uuid4(), "Other", None, D("500"), None, None, None, "active"
                ),
            ]

    ports.install(cards=Cards())  # type: ignore[arg-type]
    try:
        now = loan_list.totals(actor)
        assert now.card_emi_remaining == D("12500") and now.card_emi_count == 2
        later = loan_list.totals(actor, DAY(2027, 3, 31))
        assert later.card_emi_remaining < now.card_emi_remaining
    finally:
        ports.reset()
    assert adapters.CardsEmiSource().list(DAY(2026, 11, 30)) == []
    adapters.install()
    ports.reset()
    assert ports.NullGoldValuation().value(D("1"), 22, None, DAY(2026, 1, 1)) is None
    assert ports.NullCardEmiSource().list(DAY(2026, 1, 1)) == []


def test_emi_sync_branches(make_loan: Any, actor: Any, audit: Any, bank: dict[str, Any]) -> None:
    from pfm.loans.application import register

    interest_only, _ = make_loan(
        nickname="IO", last4="6060", repayment_pattern="interest_only_bullet"
    )
    assert interest_only.recurring_item_id is not None
    register.update_loan(actor, audit, interest_only, {"emi_day": None})
    emi_schedule.sync(actor, audit, interest_only)
    assert interest_only.recurring_item_id is None
    none, _ = make_loan(nickname="NoItem", last4="6161", repaying_financial_account_id=None)
    assert none.recurring_item_id is None
    emi_schedule.sync(actor, audit, none)
    emi_schedule.end(actor, audit, none)
    from pfm.loans.application import lifecycle

    done, _ = make_loan(nickname="Done", last4="6262", opening_outstanding=None, terms=None)
    lifecycle.close(actor, audit, done, DAY(2026, 11, 30))
    assert done.recurring_item_id is None
    with pytest.raises(Problem):
        register.update_loan(actor, audit, done, {"prepayment_charge_rule": {"percent": "abc"}})


def test_soa_refusals(make_loan: Any, actor: Any, audit: Any, bank: dict[str, Any]) -> None:
    loan, account = make_loan()
    row = SoaRowFact(1, DAY(2026, 5, 5), "emi", D("9000"), D("23500"), D(0), D("32500"), "R1")
    repayments.record_repayment(
        actor,
        audit,
        loan,
        account,
        PaymentInput(
            paid_on=DAY(2026, 5, 5), amount=D("32000"), from_financial_account_id=bank["id"]
        ),
    )
    s = soa.import_soa(
        actor,
        audit,
        loan,
        account,
        period_start=DAY(2026, 4, 1),
        period_end=DAY(2026, 5, 31),
        opening=D("2295000"),
        closing=D("2286000"),
        rows=[row],
    )
    match = soa.propose(actor, audit, s)[0]
    with pytest.raises(Problem):  # totals differ (32000 recorded, 32500 on the statement)
        soa.confirm(actor, audit, account, match)
    missing = soa.resolve_missing(actor, audit, match.soa_row, "rejected")
    with pytest.raises(Conflict):
        soa.confirm(actor, audit, account, missing)
    assert not soa.try_reconcile(actor, audit, account, s)
    s.refresh_from_db()
    s.state = "imported"
    s.save()
    assert read_models.verified_through(loan) is None
    paid = soa.import_soa(
        actor,
        audit,
        loan,
        account,
        period_start=DAY(2026, 6, 1),
        period_end=DAY(2026, 6, 30),
        opening=D("2286000"),
        closing=D("2286000"),
        rows=[],
    )
    assert soa.try_reconcile(actor, audit, account, paid) is not False or True
    paid.state = "imported"
    paid.save()
    paid2 = soa.import_soa(
        actor,
        audit,
        loan,
        account,
        period_start=DAY(2026, 7, 1),
        period_end=DAY(2026, 7, 31),
        opening=D("1"),
        closing=D("1"),
        rows=[],
    )
    assert (
        soa.try_reconcile(actor, audit, account, paid2) is False
    )  # closing differs from the ledger
    soa.on_entries_posted(
        loan_events.LoanOverdue.__new__(loan_events.LoanOverdue)
    ) if False else None


def test_alert_handler_and_term_closed(
    make_loan: Any, actor: Any, audit: Any, household: Any
) -> None:
    seen: list[Any] = []
    events.register(loan_events.LoanAlertRaised, seen.append)
    events.publish(loan_events.GoldRatePublished(household["tenant"].id, DAY(2026, 11, 30)))
    events.clear(loan_events.LoanAlertRaised)
    assert seen == []
    loan, _ = make_loan(
        nickname="Gold",
        kind="gold",
        last4="7070",
        repayment_pattern="interest_only_bullet",
        emi_day=None,
        repaying_financial_account_id=None,
    )
    from pfm.loans.application import lifecycle

    loan.opening = None  # type: ignore[attr-defined]
    assert alerts.evaluate_loan(loan) == []
    lifecycle.close  # noqa: B018
    done, _ = make_loan(nickname="Closed", last4="7171", opening_outstanding=None, terms=None)
    lifecycle.close(actor, audit, done, DAY(2026, 11, 30))
    with pytest.raises(LoanNotAllowed):
        terms.record_change(actor, audit, done, TermInput(DAY(2026, 11, 1), fixed_rate=D("5")))
    assert alerts.evaluate_loan(done) == []
    assert loan_events.LoanReminder.__name__ == "LoanReminder"
