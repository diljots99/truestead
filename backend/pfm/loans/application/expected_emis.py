"""Expected EMIs and their status: upcoming, paid, bounced, overdue (US2, SC-006)."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal

from pfm.accounts.application.loan_port import LoanAccount
from pfm.ledger.application import loan_port as ledger_port
from pfm.loans.application import core, events, ports
from pfm.loans.domain.status import emi_status
from pfm.loans.infrastructure.models import Loan, LoanCharge, Repayment


@dataclass(frozen=True)
class ExpectedEmi:
    expected_id: object
    occurrence_date: dt.date
    expected_amount: Decimal | None
    status: str
    paid_on: dt.date | None
    repayment_id: object | None


def list_for(loan: Loan, today: dt.date | None = None) -> list[ExpectedEmi]:
    if loan.recurring_item_id is None:
        return []
    day = today or core.today()
    repayments = {
        r.expected_entry_id: r
        for r in Repayment.objects.filter(loan=loan, expected_entry_id__isnull=False)
    }
    bounces = list(LoanCharge.objects.filter(loan=loan, kind="bounce"))
    out = []
    for e in ledger_port.expected_for_item(loan.recurring_item_id):
        if e.state == "skipped":
            continue
        repayment = repayments.get(e.id)
        paid = e.state == "fulfilled"
        bounced = any(abs((b.charged_on - e.occurrence_date).days) <= 10 for b in bounces)
        out.append(
            ExpectedEmi(
                e.id,
                e.occurrence_date,
                e.expected_amount,
                emi_status(
                    due=e.occurrence_date, today=day, paid=paid, bounced=bounced and not paid
                ),
                repayment.paid_on if repayment else None,
                repayment.id if repayment else None,
            )
        )
    return out


def publish_overdue(loan: Loan, account: LoanAccount, today: dt.date | None = None) -> int:
    """Tell F10 about each overdue EMI (loan id, kind and date only). Returns how many."""
    from pfm.identity.application.membership import current_tenant

    count = 0
    for item in list_for(loan, today):
        if item.status == "overdue":
            ports.alerts().publish(
                events.LoanOverdue(current_tenant().id, loan.id, loan.kind, item.occurrence_date)
            )
            count += 1
    return count
