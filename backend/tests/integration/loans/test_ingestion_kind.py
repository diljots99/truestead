"""T060, T065, T022: the loan_soa statement kind, the loan link target and the audit vocabulary."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal as D
from typing import Any

import pytest

from pfm.audit.infrastructure.models import AuditRecord
from pfm.documents.application import targets
from pfm.ingestion.application import kinds
from pfm.ingestion.domain.engine import Extraction
from pfm.loans.application import audit as vocabulary
from pfm.loans.application import link_targets, soa_kind
from pfm.loans.infrastructure.models import LoanSoa
from tests.integration.loans.conftest import DAY

pytestmark = pytest.mark.django_db


def extraction(loan_id: Any, closing: str = "2285450", **fields: Any) -> Extraction:
    rows = [
        {
            "row_no": 1,
            "row_date": "2026-05-05",
            "kind": "emi",
            "principal": "9550",
            "interest": "22950",
            "total": "32500",
        }
    ]
    return Extraction(
        "incred_soa_v1",
        {
            "loan_id": str(loan_id),
            "period_start": "2026-04-01",
            "period_end": "2026-05-31",
            "opening_principal": "2295000",
            "closing_principal": closing,
            "rows": rows,
            **fields,
        },
    )


def test_kind_is_registered_and_gates(make_loan: Any) -> None:
    loan, account = make_loan()
    soa_kind.register()  # other tests clear the registry; start-up registers it
    assert kinds.get("loan_soa") is not None
    ok, bad = extraction(loan.id), extraction(loan.id, closing="1")
    assert soa_kind.gate(ok).passed and not soa_kind.gate(bad).passed
    broken = Extraction("x", {"rows": [{"row_no": "x"}]})
    assert not soa_kind.gate(broken).passed
    assert not soa_kind.gate(Extraction("x", {})).passed
    soa_kind.apply(ok, uuid.uuid4())
    row = LoanSoa.objects.get(loan=loan)
    assert row.source == "reader" and row.reader_ref == "incred_soa_v1" and row.rows.count() == 1
    assert row.closing_principal == D("2285450")
    assert account.nickname


def test_a_statement_covering_two_loans_makes_one_statement_each(make_loan: Any) -> None:
    first, _ = make_loan()
    second, _ = make_loan(nickname="Second", last4="3131")
    one, two = extraction(first.id).fields, extraction(second.id).fields
    joint = Extraction("incred_soa_v1", {"loans": [one, two]})
    assert soa_kind.gate(joint).passed
    soa_kind.apply(joint, uuid.uuid4())
    assert (
        LoanSoa.objects.filter(loan=first).count() == 1
        and LoanSoa.objects.filter(loan=second).count() == 1
    )
    worse = Extraction("x", {"loans": [one, {**two, "closing_principal": "1"}]})
    assert not soa_kind.gate(worse).passed


def test_loan_link_target(make_loan: Any, actor: Any) -> None:
    from pfm.identity.application.membership import Actor

    loan, account = make_loan()
    target = targets.get("loan")
    assert target.exists(loan.id) and not target.exists(uuid.uuid4())
    assert target.labels([loan.id]) == {loan.id: account.nickname}
    assert target.visible_to(actor, [loan.id]) == {loan.id}
    assert (
        target.visible_to(Actor(user_id=9, role="member", person_id=uuid.uuid4()), [loan.id])
        == set()
    )
    link_targets.register_all()  # idempotent


def test_every_loan_audit_action_is_in_the_vocabulary(
    make_loan: Any, actor: Any, audit: Any, bank: dict[str, Any]
) -> None:
    from pfm.loans.application import lifecycle, repayments, terms
    from pfm.loans.application.register import TermInput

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
    terms.record_change(
        actor, audit, loan, TermInput(DAY(2026, 9, 1), fixed_rate=D("13"), tenure_months=80)
    )
    done, _ = make_loan(nickname="E", last4="8080", opening_outstanding=None, terms=None)
    lifecycle.close(actor, audit, done, dt.date(2026, 11, 30))
    lifecycle.reopen(actor, audit, done, "oops")
    used = {r.action for r in AuditRecord.objects.filter(object_type__startswith="loan")}
    assert used and used <= vocabulary.ACTIONS
