"""Tax records for F14 (FR-027, research R22): facts only, per financial year."""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from decimal import Decimal

from django.db import transaction

from pfm.accounts.application import loan_port
from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.problems import Problem
from pfm.identity.application.membership import Actor
from pfm.loans.application import core, read_models
from pfm.loans.infrastructure.models import InterestCertificate, Loan


def fy_range(fy: str) -> tuple[dt.date, dt.date]:
    try:
        start = int(fy[:4])
        if fy[4] != "-" or int(fy[5:]) != (start + 1) % 100:
            raise ValueError
    except (ValueError, IndexError) as exc:
        raise Problem("Write the financial year like 2026-27.") from exc
    return dt.date(start, 4, 1), dt.date(start + 1, 3, 31)


@dataclass(frozen=True)
class TaxSummary:
    financial_year: str
    interest_paid: Decimal
    principal_repaid: Decimal
    purpose: str | None
    holders: list[tuple[uuid.UUID, Decimal, Decimal]]
    certificate_interest: Decimal | None
    difference_interest: Decimal | None
    flagged: bool


def summary(loan: Loan, account: loan_port.LoanAccount, fy: str) -> TaxSummary:
    start, end = fy_range(fy)
    rows = [r for r in read_models.current_repayments(loan) if start <= r.paid_on <= end]
    interest = sum((Decimal(r.interest_amount) for r in rows), start=Decimal(0))
    principal = sum((Decimal(r.principal_amount) for r in rows), start=Decimal(0))
    cert = (
        InterestCertificate.objects.filter(loan=loan, financial_year=fy)
        .order_by("-created_at")
        .first()
    )
    holders = [
        (h.person_id, h.legal_pct, h.responsibility_pct) for h in loan_port.holders(account.id, end)
    ]
    return TaxSummary(
        fy,
        interest,
        principal,
        loan.purpose,
        holders,
        Decimal(cert.interest_amount) if cert else None,
        Decimal(cert.difference_interest)
        if cert and cert.difference_interest is not None
        else None,
        bool(cert and cert.flagged),
    )


@transaction.atomic
def store_certificate(
    actor: Actor,
    audit: AuditActor,
    loan: Loan,
    account: loan_port.LoanAccount,
    *,
    fy: str,
    interest_amount: Decimal,
    principal_amount: Decimal | None = None,
    document_id: uuid.UUID | None = None,
) -> InterestCertificate:
    """Keep the lender's certificate and the difference from the record; a difference flags."""
    core.require_owner(actor)
    if interest_amount < 0:
        raise Problem("The interest can't be negative.")
    recorded = summary(loan, account, fy).interest_paid
    diff = interest_amount - recorded
    cert = InterestCertificate.objects.create(
        loan=loan,
        financial_year=fy,
        interest_amount=interest_amount,
        principal_amount=principal_amount,
        document_id=document_id,
        difference_interest=diff,
        flagged=diff != 0,
        created_by=audit.actor_id,
    )
    record_audit(
        audit,
        "record",
        "loan_interest_certificate",
        cert.id,
        after={"fy": fy, "difference": str(diff)},
    )
    return cert  # type: ignore[no-any-return]
