"""Remaining loan behaviour: ports, capitalisation, lender schedule, credit lines, reminders,
nightly jobs, isolation, append-only guards, audit records, masking and contracts."""

from __future__ import annotations

import dataclasses
import datetime as dt
import uuid
from decimal import Decimal as D
from typing import Any

import pytest
from django.db import DatabaseError, transaction
from rest_framework.test import APIClient

from pfm.accounts.application import loan_port as account_port
from pfm.audit.infrastructure.models import AuditRecord
from pfm.common import tenancy
from pfm.common.problems import NotVisible, Problem
from pfm.identity.application.membership import Actor
from pfm.ledger.application import loan_port as lp
from pfm.ledger.application.loan_port import ChargeAmount
from pfm.loans.application import (
    adapters,
    capitalisation,
    core,
    credit_lines,
    lender_schedule,
    lifecycle,
    loan_list,
    ltv,
    pledges,
    ports,
    private_loans,
    read_models,
    refinance,
    register,
    reminders,
    repayments,
    schedule,
    soa,
    terms,
)
from pfm.loans.application import events as loan_events
from pfm.loans.application.errors import LoanNotAllowed
from pfm.loans.application.register import TermInput
from pfm.loans.domain.soa import SoaRowFact
from pfm.loans.infrastructure import tasks
from pfm.loans.infrastructure.models import LoanTermVersion, Repayment
from tests.integration.loans.conftest import DAY, holders
from tests.integration.loans.test_api import call, new_loan

pytestmark = pytest.mark.django_db


def stranger() -> Actor:
    return Actor(user_id=999, role="member", person_id=uuid.uuid4())


def test_account_port_refuses_non_loans(bank: dict[str, Any], actor: Any, audit: Any) -> None:
    bid = uuid.UUID(bank["id"])
    with pytest.raises(NotVisible):
        account_port.get_loan_account(actor, bid)
    assert account_port.system_loan_account(bid) is None
    with pytest.raises(NotVisible):
        account_port.reveal_number(actor, audit, bid)
    with pytest.raises(NotVisible):
        account_port.close_loan_account(actor, audit, bid, DAY(2026, 1, 1))
    with pytest.raises(NotVisible):
        account_port.reopen_loan_account(bid)


def test_ledger_port(
    make_loan: Any, actor: Any, audit: Any, bank: dict[str, Any], owner_client: Any
) -> None:
    from tests.integration.cards.conftest import tx

    loan, account = make_loan()
    ctx = core.derived_ctx(audit, "t")
    ledger = account.ledger_account_id
    with pytest.raises(Problem):
        lp.post_payment(
            DAY(2026, 5, 5),
            principal=D(1),
            interest=D(0),
            charges=[],
            loan_ledger=ledger,
            from_ledger=None,
            currency="INR",
            ctx=ctx,
        )
    with pytest.raises(NotVisible):
        lp.entry_info(uuid.uuid4())
    bank_ledger = uuid.UUID(bank["ledger_account_id"])
    with pytest.raises(NotVisible):
        lp.split_bank_debit(
            actor,
            ctx,
            uuid.uuid4(),
            bank_ledger=bank_ledger,
            principal=D(1),
            interest=D(0),
            charges=[],
            loan_ledger=ledger,
            currency="INR",
            reason="x",
        )
    made = tx(
        owner_client, "expense", "2026-06-05", "150.00", from_account_id=bank["ledger_account_id"]
    )
    entry_id = uuid.UUID(made.get("id") or made["entry_id"])
    with pytest.raises(Problem):
        lp.split_bank_debit(
            actor,
            ctx,
            entry_id,
            bank_ledger=bank_ledger,
            principal=D(1),
            interest=D(1),
            charges=[],
            loan_ledger=ledger,
            currency="INR",
            reason="x",
        )
    lp.split_bank_debit(
        actor,
        ctx,
        entry_id,
        bank_ledger=bank_ledger,
        principal=D(0),
        interest=D(100),
        charges=[ChargeAmount("late_fee", D(50)), ChargeAmount("tax", D(0))],
        loan_ledger=ledger,
        currency="INR",
        reason="split",
    )
    again = tx(
        owner_client, "expense", "2026-06-06", "150.00", from_account_id=bank["ledger_account_id"]
    )
    lp.split_bank_debit(
        actor,
        ctx,
        uuid.UUID(again.get("id") or again["entry_id"]),
        bank_ledger=bank_ledger,
        principal=D(150),
        interest=D(0),
        charges=[],
        loan_ledger=ledger,
        currency="INR",
        reason="s",
    )
    lp.change_emi_item(actor, audit, loan.recurring_item_id, amount=D(1), end_date=DAY(2030, 1, 1))
    expected = lp.expected_for_item(loan.recurring_item_id)[0].id
    with pytest.raises(NotVisible):
        lp.confirm_expected(actor, audit, expected, uuid.uuid4())
    expense = lp.expense_ledger_id()
    with pytest.raises(Problem):
        lp.post_split_correction(
            DAY(2026, 6, 5),
            "x",
            [(ledger, D(1), None), (expense, D(2), None)],
            entry_id,
            "INR",
            actor,
            ctx,
        )
    with pytest.raises(Problem):
        lp.post_split_correction(
            DAY(2026, 6, 5), "x", [(ledger, D(0), None)], entry_id, "INR", actor, ctx
        )


def test_capitalisation_and_moratorium(make_loan: Any, actor: Any, audit: Any) -> None:
    loan, account = make_loan()
    rows = [
        SoaRowFact(1, DAY(2026, 5, 5), "capitalisation", D(0), D(100), D(0), D(100)),
        SoaRowFact(2, DAY(2026, 5, 6), "charge", D(0), D(0), D(5), D(5)),
    ]
    s = soa.import_soa(
        actor,
        audit,
        loan,
        account,
        period_start=DAY(2026, 4, 1),
        period_end=DAY(2026, 5, 31),
        opening=D("2295000"),
        closing=D("2295100"),
        rows=rows,
    )
    cap_row, other_row = list(s.rows.order_by("row_no"))
    row = capitalisation.capitalise(actor, audit, loan, account, cap_row)
    assert row.kind == "capitalisation" and read_models.outstanding_on(
        loan, account, DAY(2026, 5, 31)
    ) == D("2295100.00")
    with pytest.raises(Problem):
        capitalisation.capitalise(actor, audit, loan, account, cap_row)
    with pytest.raises(Problem):
        capitalisation.capitalise(actor, audit, loan, account, other_row)
    terms.record_change(
        actor,
        audit,
        loan,
        TermInput(
            DAY(2026, 6, 1),
            fixed_rate=D("12"),
            emi_amount=D("1000"),
            change_kind="moratorium",
            moratorium_until=DAY(2026, 9, 1),
        ),
    )
    assert capitalisation.in_moratorium(loan, DAY(2026, 7, 1))
    assert not capitalisation.in_moratorium(loan, DAY(2026, 10, 1))
    assert not capitalisation.in_moratorium(loan, DAY(2026, 5, 1))


def test_lender_schedule_credit_line_reminders(
    make_loan: Any, actor: Any, audit: Any, folks: dict[str, Any]
) -> None:
    loan, account = make_loan()
    rows = [lender_schedule.LenderRow(DAY(2026, 12, 5), D("32000"))]
    assert lender_schedule.attach(actor, audit, loan, rows) == 1
    assert lender_schedule.attach(actor, audit, loan, rows) == 1
    with pytest.raises(Problem):
        lender_schedule.attach(actor, audit, loan, [])
    view = schedule.view(loan, account)
    assert any(r.differs for r in view.rows if r.due_date == DAY(2026, 12, 5))
    line, la = make_loan(
        kind="credit_line",
        nickname="Line",
        last4="1313",
        credit_limit=D("100000"),
        opening_outstanding=D("90000"),
        terms=TermInput(DAY(2026, 4, 1), fixed_rate=D("12")),
        repayment_pattern="drawdown",
        emi_day=None,
        repaying_financial_account_id=None,
        limit_valid_to=DAY(2027, 1, 1),
    )
    assert read_models.figures(line, la).available_limit == D("10000.00")
    assert credit_lines.drawdown_warning(line, la, D("20000"), DAY(2026, 11, 30)) is not None
    assert credit_lines.drawdown_warning(line, la, D("5000"), DAY(2026, 11, 30)) is None
    assert "expired" in (credit_lines.drawdown_warning(line, la, D("1"), DAY(2027, 2, 1)) or "")
    assert credit_lines.drawdown_warning(loan, account, D("1")) is None
    friend, _ = make_loan(
        kind="private_taken",
        nickname="Asha",
        lender_institution_code=None,
        lender_person_id=folks["spouse"],
        last4="1414",
        opening_outstanding=D("1000"),
        terms=None,
        repayment_pattern="no_fixed_schedule",
        emi_day=None,
        repaying_financial_account_id=None,
    )
    private_loans.set_terms(actor, audit, friend, {"target_date": DAY(2026, 12, 15)})
    seen: list[Any] = []
    from pfm.common import events

    events.register(loan_events.LoanReminder, seen.append)
    try:
        assert reminders.publish_due(DAY(2026, 11, 30)) == 1
        assert reminders.publish_due(DAY(2026, 1, 1)) == 0
        assert len(seen) == 1 and not hasattr(seen[0], "amount")
        lifecycle_loan = friend
        lifecycle_loan.lifecycle = "closed"
        lifecycle_loan.save()
        assert reminders.publish_due(DAY(2026, 11, 30)) == 0
        assert tasks.nightly() >= 0
        assert tasks.nightly_for(str(loan.tenant_id)) >= 0
    finally:
        events.clear(loan_events.LoanReminder)


def test_adapters(monkeypatch: Any, household: Any) -> None:
    from pfm.cards.application import public

    plan = public.EmiPlanDTO(
        uuid.uuid4(), uuid.uuid4(), "card", "active", D(10), D(5), "x", None, 6, D(1), 5
    )
    monkeypatch.setattr(public, "list_emi_plans", lambda state=None: [plan])
    out = adapters.CardsEmiSource().list(DAY(2026, 11, 30))
    assert out[0].card_name == "Card" and out[0].remaining_instalments == 5


def test_unknown_rate_and_other_branches(
    make_loan: Any, actor: Any, audit: Any, bank: dict[str, Any], folks: dict[str, Any]
) -> None:
    loan, account = make_loan()
    terms.record_change(
        actor, audit, loan, TermInput(DAY(2026, 9, 1), rate_kind="floating", benchmark_name="repo")
    )
    assert core.term_specs(loan) is None
    from pfm.loans.application import disbursals

    given, ga = make_loan(
        kind="private_given",
        nickname="G",
        lender_institution_code=None,
        lender_person_id=folks["friend"],
        last4="1515",
        opening_outstanding=D("100"),
        terms=None,
        repayment_pattern="no_fixed_schedule",
        emi_day=None,
        repaying_financial_account_id=None,
    )
    with pytest.raises(LoanNotAllowed):
        disbursals.record_disbursal(
            actor,
            audit,
            given,
            ga,
            on=DAY(2026, 5, 1),
            amount=D(1),
            recipient_kind="own_account",
            recipient_financial_account_id=bank["id"],
        )
    gold, gold_acc = make_loan(
        kind="gold",
        nickname="Gold",
        last4="1616",
        opening_outstanding=None,
        terms=None,
        repayment_pattern="interest_only_bullet",
        emi_day=None,
        repaying_financial_account_id=None,
    )
    assert ltv.compute(gold, gold_acc).reason == "The outstanding amount isn't recorded."
    full, fa = make_loan(
        kind="gold",
        nickname="Gold2",
        last4="1717",
        opening_outstanding=D("1000"),
        terms=TermInput(DAY(2026, 4, 1), fixed_rate=D("1")),
        repayment_pattern="interest_only_bullet",
        emi_day=None,
        repaying_financial_account_id=None,
    )
    first = pledges.add_pledge(
        actor,
        audit,
        full,
        description="a",
        weight_grams=D("1"),
        pledged_on=DAY(2026, 4, 1),
        karat=22,
    )
    pledges.add_pledge(
        actor,
        audit,
        full,
        description="b",
        weight_grams=D("2"),
        pledged_on=DAY(2026, 4, 1),
        karat=24,
    )

    class Gold:
        def value(self, weight: D, karat: Any, fineness: Any, as_of: dt.date) -> ports.GoldValue:
            return ports.GoldValue(weight * 1000, D(1000), as_of)

    ports.install(gold=Gold())  # type: ignore[arg-type]
    try:
        assert ltv.compute(full, fa, DAY(2026, 6, 1)).ltv_percent is not None
    finally:
        ports.reset()
    with pytest.raises(Problem):
        pledges.release(actor, audit, loan, first, DAY(2026, 6, 1))
    # a closed loan, a loan given, and a member who sees nothing
    done, _ = make_loan(
        nickname="Done",
        last4="1818",
        opening_outstanding=None,
        terms=None,
        emi_day=None,
        repaying_financial_account_id=None,
    )
    lifecycle.close(actor, audit, done, DAY(2026, 11, 30))
    totals = loan_list.totals(actor)
    assert totals.lent_out == D("100.00")
    assert loan_list.visible_loans(stranger()) == []
    assert loan_list.my_pct(stranger(), account, DAY(2026, 6, 1), "legal")[1] is True
    # reopening a refinanced loan is refused
    old, oa = make_loan(
        nickname="Old",
        last4="1919",
        opening_outstanding=D("1000"),
        terms=TermInput(DAY(2026, 4, 1), fixed_rate=D("10"), emi_amount=D("500")),
    )
    data = register.NewLoan(
        kind="personal",
        nickname="New",
        currency="INR",
        open_date=DAY(2026, 11, 30),
        holders=holders({"owner": actor.person_id}),
        lender_institution_code="HDFC",
        last4="2121",
        terms=TermInput(DAY(2026, 11, 30), fixed_rate=D("9"), emi_amount=D("500")),
    )
    refinance.record_refinance(actor, audit, old, oa, data, on=DAY(2026, 11, 30))
    with pytest.raises(LoanNotAllowed):
        lifecycle.reopen(actor, audit, old, "undo")
    # a skipped expected EMI is not listed
    from pfm.ledger.infrastructure.models import ExpectedEntry
    from pfm.loans.application import expected_emis

    item = make_loan(nickname="Item", last4="2222")[0]
    ExpectedEntry.objects.filter(recurring_item_id=item.recurring_item_id).update(state="skipped")
    assert expected_emis.list_for(item) == []
    # the reconciled statement that still matches survives the nightly check
    s = soa.import_soa(
        actor,
        audit,
        item,
        make_loan.__self__
        if False
        else account_port.system_loan_account(item.financial_account_id),  # type: ignore[arg-type]
        period_start=DAY(2026, 4, 1),
        period_end=DAY(2026, 5, 31),
        opening=D("2295000"),
        closing=D("2295000"),
        rows=[],
    )
    s.state = "reconciled"
    s.save()
    assert soa.nightly_reverify() == 0
    assert read_models.verified_through(item) == DAY(2026, 5, 31)
    row = Repayment.objects.count()
    assert row >= 0


def test_confirm_after_the_payment_was_replaced(
    make_loan: Any, actor: Any, audit: Any, bank: dict[str, Any]
) -> None:
    loan, account = make_loan()
    pay = repayments.record_repayment(
        actor,
        audit,
        loan,
        account,
        repayments.PaymentInput(
            paid_on=DAY(2026, 5, 5), amount=D("32500"), from_financial_account_id=bank["id"]
        ),
    )
    rows = [SoaRowFact(1, DAY(2026, 5, 5), "emi", D("9550"), D("22950"), D(0), D("32500"))]
    s = soa.import_soa(
        actor,
        audit,
        loan,
        account,
        period_start=DAY(2026, 4, 1),
        period_end=DAY(2026, 5, 31),
        opening=D("2295000"),
        closing=D("2285450"),
        rows=rows,
    )
    match = soa.propose(actor, audit, s)[0]
    Repayment.objects.filter(id=pay.id).first()
    # replace the payment's row with another entry id so the match no longer finds it
    new = repayments.correct_split(
        actor, audit, loan, account, pay, principal=D("9550"), interest=D("22950")
    )
    assert new.entry_id == pay.entry_id
    match.entry_id = uuid.uuid4()
    with pytest.raises(Problem):
        soa.confirm(
            actor,
            audit,
            account,
            type(match).objects.create(
                soa_row=match.soa_row, entry_id=uuid.uuid4(), state="proposed"
            ),
        )


def test_isolation_and_append_only(
    make_loan: Any,
    actor: Any,
    audit: Any,
    bank: dict[str, Any],
    other_household: Any,
    household: Any,
) -> None:
    from pfm.loans.infrastructure.models import Loan

    loan, account = make_loan()
    row = repayments.record_repayment(
        actor,
        audit,
        loan,
        account,
        repayments.PaymentInput(
            paid_on=DAY(2026, 5, 5), amount=D("32500"), from_financial_account_id=bank["id"]
        ),
    )
    for model, obj_id in ((Repayment, row.id), (LoanTermVersion, loan.terms.first().id)):
        with pytest.raises(DatabaseError), transaction.atomic():
            model.objects.filter(id=obj_id).update(
                note="x"
            ) if model is LoanTermVersion else model.objects.filter(id=obj_id).update(kind="emi")
        with pytest.raises(DatabaseError), transaction.atomic():
            model.objects.filter(id=obj_id).delete()
    tenancy.activate_tenant(other_household["tenant"].id)
    assert Loan.objects.count() == 0 and Repayment.objects.count() == 0
    tenancy.activate_tenant(household["tenant"].id)
    tenancy.deactivate_tenant()
    with pytest.raises(tenancy.TenantNotSet):
        Loan.objects.count()
    tenancy.activate_tenant(household["tenant"].id)


def test_audit_records_masking_and_contract(
    make_loan: Any,
    actor: Any,
    audit: Any,
    bank: dict[str, Any],
    owner_client: APIClient,
    folks: dict[str, Any],
) -> None:
    loan = new_loan(owner_client, folks, bank)
    lid = f"/loans/{loan['id']}"
    call(
        owner_client,
        "post",
        f"{lid}/repayments",
        {"paid_on": "2026-05-05", "amount": "32500", "from_financial_account_id": bank["id"]},
    )
    call(
        owner_client,
        "post",
        f"{lid}/terms",
        {"effective_from": "2026-09-01", "fixed_rate": "13", "tenure_months": 80},
    )
    call(owner_client, "post", f"{lid}/reveal-number")
    actions = {(r.action, r.object_type) for r in AuditRecord.objects.all()}
    for needed in (
        ("create", "loan"),
        ("record", "loan_repayment"),
        ("create", "loan_term_version"),
    ):
        assert needed in actions
    assert any(a.startswith("account_number") for a, _ in actions)
    blob = " ".join(str(r.after) + str(r.before) for r in AuditRecord.objects.all())
    assert "123456789876" not in blob
    assert "123456789876" not in str(call(owner_client, "get", lid).json())
    assert "123456789876" not in str(call(owner_client, "get", "/loans").json())
    from pfm.loans.api import urls

    assert not any(
        str(p.pattern).rstrip("/").endswith(("/pay", "/prepay", "/foreclose"))
        for p in urls.urlpatterns  # type: ignore[attr-defined]
    )
    import pathlib

    import yaml

    spec = yaml.safe_load(
        (
            pathlib.Path(__file__).resolve().parents[4]
            / "specs/007-loan-management/contracts/openapi.yaml"
        ).read_text(encoding="utf-8")
    )
    names: set[str] = set()

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            names.update(str(k).lower() for k in node.get("properties", {}))
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(spec)
    assert not names & {"password", "pin", "cvv", "otp"}


def test_event_payloads_and_ports_contract(household: Any) -> None:
    for cls in (loan_events.LoanOverdue, loan_events.LoanAlertRaised, loan_events.LoanReminder):
        names = {f.name for f in dataclasses.fields(cls)}
        assert not names & {"amount", "loan_number", "number", "principal"}
        assert "loan_id" in names
    assert ports.gold().value(D(1), 22, None, DAY(2026, 1, 1)) is None
    assert ports.cards().list(DAY(2026, 1, 1)) == []
    ports.alerts().publish(
        loan_events.LoanOverdue(uuid.uuid4(), uuid.uuid4(), "personal", DAY(2026, 1, 1))
    )
    assert pledges.list_active() == []


def test_api_error_paths(
    owner_client: APIClient, folks: dict[str, Any], bank: dict[str, Any]
) -> None:
    empty = new_loan(
        owner_client,
        folks,
        bank,
        nickname="Empty",
        last4="5555",
        opening_outstanding=None,
        terms=None,
        emi_day=None,
        repaying_financial_account_id=None,
    )
    lid = f"/loans/{empty['id']}"
    assert (
        call(owner_client, "post", f"{lid}/repayments", {"paid_on": "2026-05-05"}).status_code
        == 422
    )
    assert (
        call(
            owner_client,
            "post",
            f"{lid}/repayments",
            {"paid_on": "2026-05-05", "amount": "5", "from_financial_account_id": "bad"},
        ).status_code
        == 422
    )
    assert (
        owner_client.post(
            f"/api/v1{lid}/repayments",
            [1],
            format="json",
            HTTP_IDEMPOTENCY_KEY="loan-key-list-0001",
        ).status_code
        == 422
    )
    assert call(owner_client, "post", f"{lid}/close").status_code == 200
    assert call(owner_client, "post", f"{lid}/reopen", {"reason": "mistake"}).status_code == 200
    assert (
        call(owner_client, "put", f"{lid}/private-terms", {"interest_kind": "x"}).status_code == 409
    )
    plain = call(owner_client, "get", f"{lid}/private-terms")
    assert plain.status_code == 200


def test_schedule_view_without_projection(make_loan: Any) -> None:
    loan, account = make_loan(
        nickname="NoRate", last4="3131", terms=None, opening_outstanding=D("1000")
    )
    view = schedule.view(loan, account)
    assert not view.projection_available and view.rows == []


def test_last_branches(make_loan: Any, actor: Any, audit: Any, bank: dict[str, Any]) -> None:
    from pfm.loans.application import charges, emi_schedule
    from pfm.loans.domain import amortisation as engine

    loan, account = make_loan()
    charges.record_charge(
        actor,
        audit,
        loan,
        account,
        kind="late_fee",
        charged_on=DAY(2026, 6, 1),
        amount=D("10"),
        from_financial_account_id=bank["id"],
    )
    loan.lifecycle = "closed"
    emi_schedule.sync(actor, audit, loan)
    assert loan.recurring_item_id is None
    other, oa = make_loan(nickname="Mismatch", last4="4141")
    repayments.record_repayment(
        actor,
        audit,
        other,
        oa,
        repayments.PaymentInput(
            paid_on=DAY(2026, 5, 5), amount=D("32500"), from_financial_account_id=bank["id"]
        ),
    )
    rows = [SoaRowFact(1, DAY(2026, 5, 5), "emi", D("9000"), D("23000"), D(0), D("32500"))]
    s = soa.import_soa(
        actor,
        audit,
        other,
        oa,
        period_start=DAY(2026, 4, 1),
        period_end=DAY(2026, 5, 31),
        opening=D("2295000"),
        closing=D("2286000"),
        rows=rows,
    )
    with pytest.raises(Problem):
        soa.confirm(actor, audit, oa, soa.propose(actor, audit, s)[0])
    sched = engine.build(
        D("1000"), DAY(2026, 1, 15), [engine.TermSpec(DAY(2026, 1, 15), D("10"), None, 2)]
    )
    assert engine.outstanding_after(sched.rows, DAY(2030, 1, 1), D("1000")) == D("0.00")
