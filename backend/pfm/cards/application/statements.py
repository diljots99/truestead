"""The F03 ports `check_summary` and `record_statement` (OQ-3) and statement reads.

`check_summary` is pure. `record_statement` runs in F03's posting transaction: it proves the
summary, stores it, compares it with the posted lines, files instalments and points, classifies
charge lines and attributes add-on spends. A failing identity raises and stores nothing.
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from django.db import transaction

from pfm.accounts.application import card_port
from pfm.audit.application.services import SYSTEM, AuditActor, record_audit
from pfm.cards.application import classification, emi, fmt
from pfm.cards.application import events as card_events
from pfm.cards.application.dto import (
    CardSummary,
    DocumentRef,
    LineHolder,
    MismatchFlag,
    PointsLine,
    RecordedStatement,
    SummaryCheck,
)
from pfm.cards.application.errors import IdentityFailed
from pfm.cards.application.profiles import profile_for
from pfm.cards.domain import points as points_rules
from pfm.cards.domain import summary as rules
from pfm.cards.infrastructure.models import (
    AddOnCard,
    CardLineHolder,
    CardProfile,
    CardStatement,
    CardStatementPoints,
    SummaryMismatch,
)
from pfm.common import events
from pfm.common.clock import household_today
from pfm.common.ids import uuid7
from pfm.common.problems import Problem
from pfm.identity.application.membership import current_tenant
from pfm.ledger.application import accounts_port

ZERO = Decimal(0)


def figures_of(summary: CardSummary) -> rules.Figures:
    return rules.Figures(
        summary.opening,
        summary.purchases,
        summary.emis_billed,
        summary.interest,
        summary.fees,
        summary.taxes,
        summary.payments_credits,
        summary.total_due,
    )


def check_summary(account_id: uuid.UUID, summary: CardSummary) -> SummaryCheck:
    """The verification gate (FR-002). Pure: no writes."""
    failure = rules.check_identity(figures_of(summary))
    if failure is None:
        return SummaryCheck(True)
    return SummaryCheck(False, failure.computed_total, failure.difference)


def _existing_for_document(profile: CardProfile, document_id: uuid.UUID) -> CardStatement | None:
    return CardStatement.objects.filter(profile=profile, document_id=document_id).first()


def _compare(
    summary: CardSummary, lines: list[accounts_port.PostedLine], types: dict[uuid.UUID, str]
) -> list[rules.LineMismatch]:
    # on a card (a liability) a charge is a credit line and a payment or refund a debit line
    charges = [ln for ln in lines if ln.side == "C"]
    credits = [ln for ln in lines if ln.side == "D"]
    total_charges = sum((ln.amount.amount for ln in charges), ZERO)
    total_credits = sum((ln.amount.amount for ln in credits), ZERO)
    wanted: dict[str, Decimal] = {"payments_credits": summary.payments_credits}
    found: dict[str, Decimal] = {"payments_credits": total_credits}
    if not summary.breakdown_known:
        wanted["purchases"], found["purchases"] = summary.purchases, total_charges
        return rules.compare_lines(wanted, found)

    def by(kinds: tuple[str, ...]) -> Decimal:
        return sum((ln.amount.amount for ln in charges if types.get(ln.entry_id) in kinds), ZERO)

    wanted.update(fees=summary.fees, taxes=summary.taxes, interest=summary.interest)
    found.update(
        fees=by(classification.FEE_TYPES),
        taxes=by(("tax_on_charge",)),
        interest=by(classification.INTEREST_TYPES),
    )
    if summary.emis_billed == ZERO:
        typed = by((*classification.FEE_TYPES, "tax_on_charge", *classification.INTEREST_TYPES))
        wanted["purchases"], found["purchases"] = summary.purchases, total_charges - typed
    return rules.compare_lines(wanted, found)


def _store_points(statement: CardStatement, line: PointsLine) -> list[str]:
    previous = (
        CardStatementPoints.objects.filter(
            statement__profile=statement.profile,
            statement__superseded_by__isnull=True,
            statement__statement_date__lt=statement.statement_date,
        )
        .order_by("-statement__statement_date")
        .first()
    )
    ok = points_rules.chain_ok(line.opening, line.earned, line.redeemed, line.expired, line.closing)
    continues = points_rules.continues(previous.closing if previous else None, line.opening)
    CardStatementPoints.objects.create(
        statement=statement,
        opening=line.opening,
        earned=line.earned,
        redeemed=line.redeemed,
        expired=line.expired,
        closing=line.closing,
        expiring_soon_points=line.expiring_soon_points,
        expiring_on=line.expiring_on,
        chain_ok=ok,
        continues_previous=continues,
    )
    return (["points_chain_broken"] if not ok else []) + (
        ["points_not_continuous"] if continues is False else []
    )


def _attribute(
    audit: AuditActor, profile: CardProfile, holders: tuple[LineHolder, ...] | list[LineHolder]
) -> None:
    """Add-on holder attribution from the first import (T117)."""
    add_ons = {a.last4: a for a in AddOnCard.objects.filter(profile=profile)}
    primary = card_port.holders(profile.account_id, current_day())
    for holder in holders:
        add_on = add_ons.get(holder.last4 or "")
        # an account always has a holder, so the primary holder is the fallback
        person = holder.person_id or (add_on.holder_person_id if add_on else primary[0].person_id)
        CardLineHolder.objects.create(
            entry_id=holder.entry_id,
            add_on=add_on,
            person_id=person,
            source=CardLineHolder.Source.STATEMENT,
            created_by=audit.actor_id,
        )


def current_day() -> dt.date:
    return household_today(current_tenant().time_zone)


@transaction.atomic
def record_statement(
    account_id: uuid.UUID,
    summary: CardSummary,
    document: DocumentRef,
    posted_entry_ids: list[uuid.UUID],
    holders: list[LineHolder] | None = None,
    audit: AuditActor = SYSTEM,
) -> RecordedStatement:
    card = card_port.system_card(account_id)
    if card is None:
        raise Problem("That isn't a credit card.")
    profile = profile_for(account_id)
    existing = _existing_for_document(profile, document.document_id)
    if existing is not None:
        return RecordedStatement(existing.id, already_recorded=True)
    failure = rules.check_identity(figures_of(summary))
    if failure is not None:
        raise IdentityFailed(failure.computed_total, failure.difference)

    new_id = uuid7()
    old = CardStatement.objects.filter(
        profile=profile, statement_date=summary.statement_date, superseded_by__isnull=True
    ).first()
    if old is not None:  # the newest row wins; the old one is kept, never edited
        CardStatement.objects.filter(id=old.id).update(superseded_by_id=new_id)
    row: CardStatement = CardStatement.objects.create(
        id=new_id,
        profile=profile,
        statement_date=summary.statement_date,
        period_start=summary.period_start,
        period_end=summary.period_end,
        due_date=summary.due_date,
        opening_balance=summary.opening,
        purchases=summary.purchases,
        emis_billed=summary.emis_billed,
        interest=summary.interest,
        fees=summary.fees,
        taxes=summary.taxes,
        payments_credits=summary.payments_credits,
        new_emi_conversions=summary.new_emi_conversions,
        total_due=summary.total_due,
        minimum_due=summary.minimum_due,
        source=CardStatement.Source.DOCUMENT,
        document_id=document.document_id,
        source_ref=document.source_ref,
        identity_result=CardStatement.Identity.BALANCED,
        fact_status=CardStatement.Fact.VERIFIED,
        created_by=audit.actor_id,
    )
    lines = accounts_port.entry_lines_on_account(card.ledger_account_id, posted_entry_ids)
    types = classification.classify_posted(audit, profile, lines)
    flags: list[str] = []
    mismatches = _compare(summary, lines, types)
    for m in mismatches:
        SummaryMismatch.objects.create(
            statement=row, kind=m.kind, summary_amount=m.summary_amount, lines_amount=m.lines_amount
        )
    if summary.points is not None:
        flags += _store_points(row, summary.points)
    if holders:
        _attribute(audit, profile, holders)
    flags += emi.file_statement_emi(audit, profile, card, row, summary)
    record_audit(
        audit,
        "record_statement",
        "card_statement",
        row.id,
        after={
            "statement_date": str(row.statement_date),
            "total_due": str(row.total_due),
            "mismatches": [m.kind for m in mismatches],
            "supersedes": str(old.id) if old else None,
        },
    )
    events.publish(
        card_events.CardBillRecorded(
            current_tenant().id,
            account_id,
            row.id,
            row.due_date,
            row.total_due,
            row.minimum_due,
        )
    )
    return RecordedStatement(
        row.id,
        superseded_id=old.id if old else None,
        mismatches=tuple(
            MismatchFlag(m.kind, m.summary_amount, m.lines_amount) for m in mismatches
        ),
        flags=tuple(flags),
    )


def current_statements(
    profile: CardProfile, *, with_mismatches: bool = False
) -> list[CardStatement]:
    """Statements not superseded, newest statement date first.

    `with_mismatches` reads every statement's mismatches in one extra query, for a caller that
    is about to show them (otherwise each statement would query its own).
    """
    rows = CardStatement.objects.filter(profile=profile, superseded_by__isnull=True)
    if with_mismatches:
        rows = rows.prefetch_related("mismatches")
    return list(rows.order_by("-statement_date"))


def statement_json(st: CardStatement, currency: str = "INR") -> dict[str, object]:
    def money(v: Decimal | None) -> dict[str, str] | None:
        return fmt.money(v, currency)

    return {
        "id": str(st.id),
        "statement_date": st.statement_date.isoformat(),
        "period_start": st.period_start.isoformat() if st.period_start else None,
        "period_end": st.period_end.isoformat() if st.period_end else None,
        "due_date": st.due_date.isoformat() if st.due_date else None,
        "opening_balance": money(st.opening_balance),
        "purchases": money(st.purchases),
        "emis_billed": money(st.emis_billed),
        "interest": money(st.interest),
        "fees": money(st.fees),
        "taxes": money(st.taxes),
        "payments_credits": money(st.payments_credits),
        "new_emi_conversions": money(st.new_emi_conversions),
        "total_due": money(st.total_due),
        "minimum_due": money(st.minimum_due),
        "source": st.source,
        "fact_status": st.fact_status,
        "identity_result": st.identity_result,
        "document_id": str(st.document_id) if st.document_id else None,
        "superseded": st.superseded_by_id is not None,
        "mismatches": [
            {
                "kind": m.kind,
                "summary_amount": money(m.summary_amount),
                "lines_amount": money(m.lines_amount),
            }
            for m in st.mismatches.all()
        ],
    }
