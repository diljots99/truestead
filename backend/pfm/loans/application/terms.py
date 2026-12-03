"""Term history: rate, EMI and tenure changes, effective-dated, append-only (US4, research R7)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from django.db import transaction

from pfm.audit.application.services import AuditActor
from pfm.common.problems import Conflict, Problem
from pfm.identity.application.membership import Actor
from pfm.loans.application import core, emi_schedule, register
from pfm.loans.application.errors import LoanNotAllowed
from pfm.loans.application.register import TermInput
from pfm.loans.domain.implied_rate import implied_annual_rate, rate_differs
from pfm.loans.infrastructure.models import Loan, LoanTermVersion


@transaction.atomic
def record_change(
    actor: Actor,
    audit: AuditActor,
    loan: Loan,
    data: TermInput,
    *,
    correct: bool = False,
) -> LoanTermVersion:
    """A new version from `data.effective_from`. Past EMIs keep their facts; the future is
    recomputed on read. A same-day version is refused unless `correct` supersedes it."""
    core.require_owner(actor)
    if loan.lifecycle != Loan.Lifecycle.ACTIVE:
        raise LoanNotAllowed("This loan is closed.")
    if data.change_kind not in LoanTermVersion.Change.values:
        raise Problem("That isn't a kind of change we know.")
    same_day = [t for t in core.current_terms(loan) if t.effective_from == data.effective_from]
    if same_day and not correct:
        raise Conflict("There is already a change on that date. Correct it instead.")
    if correct and not same_day:
        raise Problem("There is no change on that date to correct.")
    version = register.add_term(loan, data, audit, supersedes=same_day[0] if same_day else None)
    emi_schedule.sync(actor, audit, loan)
    return version


def history(loan: Loan) -> list[LoanTermVersion]:
    return list(LoanTermVersion.objects.filter(loan=loan).order_by("effective_from", "created_at"))


def implied_rate_check(
    loan: Loan, interest: Decimal, opening: Decimal, on: dt.date, tolerance_pp: Decimal
) -> tuple[Decimal | None, bool]:
    """(implied annual rate, possible unrecorded rate change) for one statement period."""
    implied = implied_annual_rate(interest, opening)
    term = core.term_on(loan, on)
    recorded = Decimal(term.effective_rate) if term and term.effective_rate is not None else None
    return implied, rate_differs(implied, recorded, tolerance_pp)


def months_between(start: dt.date, end: dt.date) -> int:
    return max((end.year - start.year) * 12 + end.month - start.month, 0)
