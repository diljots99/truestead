"""Statement of account: import behind the gate, match rows, correct, reconcile, detect breaks
(US3, research R10, R11). A failing gate creates nothing; the original goes to review."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from django.db import DatabaseError, transaction
from django.utils import timezone

from pfm.accounts.application import loan_port
from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.problems import Conflict, Problem
from pfm.identity.application.membership import Actor
from pfm.ledger.application import loan_port as ledger_port
from pfm.loans.application import core, read_models, repayments, terms
from pfm.loans.application import settings as loan_settings
from pfm.loans.domain import soa as domain
from pfm.loans.domain.soa import Candidate, SoaRowFact
from pfm.loans.infrastructure.models import Loan, LoanSoa, LoanSoaRow, Repayment, SoaMatch


class GateFailed(Problem):
    status = 422
    code = "soa_gate_failed"
    title = "The statement doesn't add up"


def import_soa(
    actor: Actor,
    audit: AuditActor,
    loan: Loan,
    account: loan_port.LoanAccount,
    *,
    period_start: dt.date,
    period_end: dt.date,
    opening: Decimal,
    closing: Decimal,
    rows: list[SoaRowFact],
    source: str = "manual_summary",
    document_id: uuid.UUID | None = None,
    reader_ref: str | None = None,
    reader_version: str | None = None,
) -> LoanSoa:
    core.require_owner(actor)
    if source not in ("reader", "spreadsheet", "manual_summary"):
        raise Problem("That isn't a way to import a statement.")
    if period_end < period_start:
        raise Problem("The statement period ends before it starts.")
    result = domain.gate(opening, closing, rows)
    if not result.passed:
        raise GateFailed(result.reason)
    try:
        with transaction.atomic():
            return _create(
                audit,
                loan,
                account,
                period_start,
                period_end,
                opening,
                closing,
                rows,
                source,
                document_id,
                reader_ref,
                reader_version,
            )
    except DatabaseError as exc:
        if "soa_overlap" in str(exc):
            raise Conflict("A statement for part of this period is already imported.") from exc
        raise  # pragma: no cover (an unexpected database failure is not ours to translate)


def _create(
    audit: AuditActor,
    loan: Loan,
    account: loan_port.LoanAccount,
    start: dt.date,
    end: dt.date,
    opening: Decimal,
    closing: Decimal,
    rows: list[SoaRowFact],
    source: str,
    document_id: uuid.UUID | None,
    reader_ref: str | None,
    reader_version: str | None,
) -> LoanSoa:
    interest = sum(
        (r.interest for r in rows if r.kind in ("emi", "interest_only")), start=Decimal(0)
    )
    months = Decimal(max((end.year - start.year) * 12 + end.month - start.month + 1, 1))
    implied, flag = terms.implied_rate_check(
        loan,
        interest / months if interest else Decimal(0),
        opening,
        end,
        Decimal(loan_settings.get().rate_change_tolerance_pp),
    )
    soa = LoanSoa.objects.create(
        loan=loan,
        document_id=document_id,
        source=source,
        reader_ref=reader_ref,
        reader_version=reader_version,
        period_start=start,
        period_end=end,
        opening_principal=opening,
        closing_principal=closing,
        gate_result="passed",
        platform_closing_at_import=read_models.outstanding_on(loan, account, end),
        implied_rate=implied if interest else None,
        rate_change_flag=flag and bool(interest),
        created_by=audit.actor_id,
    )
    for row in rows:
        LoanSoaRow.objects.create(
            soa=soa,
            row_no=row.row_no,
            row_date=row.row_date,
            row_kind=row.kind,
            principal=row.principal,
            interest=row.interest,
            charges=row.charges,
            total=row.total,
            reference=row.reference,
            created_by=audit.actor_id,
        )
    record_audit(
        audit,
        "import",
        "loan_soa",
        soa.id,
        after={"loan_id": str(loan.id), "source": source, "rows": len(rows)},
    )
    return soa  # type: ignore[no-any-return]


def record_imported(
    audit: AuditActor,
    loan: Loan,
    account: loan_port.LoanAccount,
    *,
    period_start: dt.date,
    period_end: dt.date,
    opening: Decimal,
    closing: Decimal,
    rows: list[SoaRowFact],
    document_id: uuid.UUID | None,
    reader_ref: str | None,
) -> LoanSoa:
    """Store a statement that already passed the gate and was confirmed in the review queue."""
    return _create(
        audit,
        loan,
        account,
        period_start,
        period_end,
        opening,
        closing,
        rows,
        "reader",
        document_id,
        reader_ref,
        None,
    )


def _facts(soa: LoanSoa) -> list[SoaRowFact]:
    return [
        SoaRowFact(
            r.row_no,
            r.row_date,
            r.row_kind,
            Decimal(r.principal),
            Decimal(r.interest),
            Decimal(r.charges),
            Decimal(r.total),
            r.reference,
        )
        for r in soa.rows.order_by("row_no")
    ]


@transaction.atomic
def propose(actor: Actor, audit: AuditActor, soa: LoanSoa) -> list[SoaMatch]:
    """Match each money row to a recorded repayment by reference, else by date window and amount."""
    core.require_owner(actor)
    loan = soa.loan
    taken = set(
        SoaMatch.objects.filter(soa_row__soa=soa, state__in=["proposed", "confirmed"]).values_list(
            "entry_id", flat=True
        )
    )
    candidates = [
        Candidate(
            str(r.entry_id),
            r.paid_on,
            Decimal(r.principal_amount) + Decimal(r.interest_amount) + Decimal(r.charges_amount),
        )
        for r in read_models.current_repayments(loan)
        if soa.period_start <= r.paid_on <= soa.period_end and r.entry_id not in taken
    ]
    window = loan_settings.get().soa_match_window_days
    by_no = {r.row_no: r for r in soa.rows.all()}
    out = []
    for proposal in domain.propose_matches(_facts(soa), candidates, window):
        row = by_no[proposal.row_no]
        out.append(
            SoaMatch.objects.create(
                soa_row=row,
                entry_id=uuid.UUID(proposal.entry_id) if proposal.entry_id else None,
                state="proposed",
                reasons=proposal.reasons,
                difference_kind=proposal.difference,
                created_by=audit.actor_id,
            )
        )
    soa.state = LoanSoa.State.RECONCILING
    soa.save()
    record_audit(audit, "propose", "loan_soa", soa.id, after={"matches": len(out)})
    return out


@transaction.atomic
def confirm(
    actor: Actor, audit: AuditActor, account: loan_port.LoanAccount, match: SoaMatch
) -> SoaMatch:
    """Accept a match: correct the split to the lender's figure, mark it Verified."""
    core.require_owner(actor)
    if match.state != "proposed" or match.entry_id is None:
        raise Conflict("Only a proposed match with an entry can be confirmed.")
    row = match.soa_row
    loan = row.soa.loan
    if SoaMatch.objects.filter(soa_row=row, state="confirmed").exists():
        raise Conflict("This row is already confirmed.")
    repayment = next(
        (r for r in read_models.current_repayments(loan) if r.entry_id == match.entry_id), None
    )
    if repayment is None:
        raise Conflict("That payment was replaced. Propose the matches again.")
    p, i = Decimal(row.principal), Decimal(row.interest)
    kind = None
    if (p, i) != (Decimal(repayment.principal_amount), Decimal(repayment.interest_amount)):
        kind = "principal" if p != Decimal(repayment.principal_amount) else "interest"
    if p + i != Decimal(repayment.principal_amount) + Decimal(repayment.interest_amount):
        raise Problem(
            "The statement's amounts differ from the payment's total. Check the payment first."
        )
    repayments.correct_split(
        actor,
        audit,
        loan,
        account,
        repayment,
        principal=p,
        interest=i,
        status="verified",
        soa_row_id=row.id,
    )
    done = SoaMatch.objects.create(
        soa_row=row,
        entry_id=match.entry_id,
        state="confirmed",
        reasons=match.reasons,
        platform_principal=repayment.principal_amount,
        platform_interest=repayment.interest_amount,
        platform_charges=repayment.charges_amount,
        difference_kind=kind or "none",
        decided_by=audit.actor_id,
        decided_at=timezone.now(),
        created_by=audit.actor_id,
    )
    record_audit(
        audit,
        "confirm",
        "loan_soa_match",
        done.id,
        after={"row": row.row_no, "difference": kind or "none"},
    )
    return done  # type: ignore[no-any-return]


@transaction.atomic
def resolve_missing(actor: Actor, audit: AuditActor, row: LoanSoaRow, how: str) -> SoaMatch:
    """ "How was this paid?" for a row with no entry: record that it was paid otherwise."""
    core.require_owner(actor)
    if how not in ("paid_otherwise", "rejected"):
        raise Problem("Say how it was paid, or reject the row.")
    match = SoaMatch.objects.create(
        soa_row=row,
        state=how,
        difference_kind="missing_entry",
        decided_by=audit.actor_id,
        decided_at=timezone.now(),
        created_by=audit.actor_id,
    )
    record_audit(
        audit, "resolve", "loan_soa_match", match.id, after={"row": row.row_no, "how": how}
    )
    return match  # type: ignore[no-any-return]


def try_reconcile(
    actor: Actor, audit: AuditActor, account: loan_port.LoanAccount, soa: LoanSoa
) -> bool:
    """Reconciled when every money row is decided and the closing principal equals the ledger."""
    core.require_owner(actor)
    money_rows = soa.rows.exclude(row_kind__in=["rate_change", "adjustment"])
    decided = {
        m.soa_row_id
        for m in SoaMatch.objects.filter(
            soa_row__soa=soa, state__in=["confirmed", "paid_otherwise"]
        )
    }
    if any(r.id not in decided for r in money_rows):
        return False
    if core.balance(account, soa.period_end) != Decimal(soa.closing_principal):
        return False
    soa.state = LoanSoa.State.RECONCILED
    soa.reconciled_at = timezone.now()
    soa.save()
    record_audit(
        audit, "reconcile", "loan_soa", soa.id, after={"closing": str(soa.closing_principal)}
    )
    return True


def on_entries_posted(event: object) -> None:
    """A posting at or before a reconciled period's end on the loan account breaks it (R11)."""
    for account_id, day in event.lines:  # type: ignore[attr-defined]
        for soa in LoanSoa.objects.filter(state=LoanSoa.State.RECONCILED, period_end__gte=day):
            account = loan_port.system_loan_account(soa.loan.financial_account_id)
            if account is not None and account.ledger_account_id == account_id:
                soa.state = LoanSoa.State.BROKEN
                soa.broken_reason = "An entry was posted inside a reconciled period."
                soa.save()
                record_audit(
                    core_system(), "break", "loan_soa", soa.id, after={"reason": soa.broken_reason}
                )


def on_entries_posted_batch(batch: list[Any]) -> None:
    """The same as `on_entries_posted` for every event of a bulk posting, with one lookup."""
    lines = [line for event in batch for line in event.lines]
    earliest = min(day for _, day in lines)
    for soa in LoanSoa.objects.filter(
        state=LoanSoa.State.RECONCILED, period_end__gte=earliest
    ).select_related("loan"):
        account = loan_port.system_loan_account(soa.loan.financial_account_id)
        if account is not None and any(
            ledger_id == account.ledger_account_id and day <= soa.period_end
            for ledger_id, day in lines
        ):
            soa.state = LoanSoa.State.BROKEN
            soa.broken_reason = "An entry was posted inside a reconciled period."
            soa.save()
            record_audit(
                core_system(), "break", "loan_soa", soa.id, after={"reason": soa.broken_reason}
            )


def core_system() -> AuditActor:
    from pfm.audit.application.services import SYSTEM

    return SYSTEM


def nightly_reverify() -> int:
    """Recheck reconciled statements; any whose closing no longer equals the ledger breaks."""
    broken = 0
    for soa in LoanSoa.objects.filter(state=LoanSoa.State.RECONCILED):
        account = loan_port.system_loan_account(soa.loan.financial_account_id)
        if account and core.balance(account, soa.period_end) != Decimal(soa.closing_principal):
            soa.state = LoanSoa.State.BROKEN
            soa.broken_reason = "The ledger no longer matches the statement's closing principal."
            soa.save()
            broken += 1
    return broken


__all__ = ["Repayment", "ledger_port"]
