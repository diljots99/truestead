"""Recurring payment proposals: detect, accept (an F01 recurring item) and dismiss (FR-028)."""

from __future__ import annotations

import uuid
from collections import defaultdict
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.categorisation.application import public
from pfm.common.money import Money
from pfm.common.problems import Conflict, NotVisible
from pfm.identity.application.membership import Actor
from pfm.insights.domain import recurring as domain
from pfm.insights.infrastructure.models import RecurringProposal
from pfm.ledger.application import recurring as ledger_recurring
from pfm.ledger.infrastructure.models import CategoryTag, JournalLine, LedgerAccount

FREQUENCY = {"weekly": "weekly", "monthly": "monthly", "quarterly": "quarterly", "yearly": "yearly"}


def _spend_by_payee() -> dict[uuid.UUID, list[tuple[JournalLine, JournalLine | None]]]:
    """Posted expense lines grouped by their entry's payee, each with its funding line."""
    payee_of = {e: info.id for e, info in public.payees_of_entries().items()}
    out: dict[uuid.UUID, list[tuple[JournalLine, JournalLine | None]]] = defaultdict(list)
    lines = JournalLine.objects.filter(
        entry_id__in=list(payee_of),
        entry__state="posted",
        entry__kind__in=["expense"],
        ledger_account__type=LedgerAccount.Type.EXPENSE,
        side="D",
    ).select_related("entry", "ledger_account")
    funding = {
        ln.entry_id: ln
        for ln in JournalLine.objects.filter(
            entry_id__in=[x.entry_id for x in lines],
            side="C",
            ledger_account__type__in=["asset", "liability"],
        )
    }
    for ln in lines:
        out[payee_of[ln.entry_id]].append((ln, funding.get(ln.entry_id)))
    return out


@transaction.atomic
def run_detection() -> list[RecurringProposal]:
    """Propose new recurring payments; a dismissed one returns only when its signature changes."""
    made: list[RecurringProposal] = []
    names = public.payee_names()
    from pfm.ledger.infrastructure.models import RecurringItem

    existing_names = {
        n.lower()
        for n in RecurringItem.objects.filter(state="active").values_list("name", flat=True)
    }
    for payee_id, pairs in _spend_by_payee().items():
        occ = [domain.Occurrence(ln.entry_id, ln.entry.entry_date, ln.amount) for ln, _ in pairs]
        found = domain.detect(payee_id, occ)
        if found is None or names.get(payee_id, "").lower() in existing_names:
            continue
        if (
            RecurringProposal.objects.filter(payee_id=payee_id, signature=found.signature)
            .exclude(state="proposed")
            .exists()
        ):
            continue
        if RecurringProposal.objects.filter(payee_id=payee_id, state="proposed").exists():
            continue
        latest_line, latest_fund = max(pairs, key=lambda x: x[0].entry.entry_date)
        tag = CategoryTag.objects.filter(line=latest_line).order_by("-version").first()
        made.append(
            RecurringProposal.objects.create(
                payee_id=payee_id,
                name=names.get(payee_id, "Recurring payment"),
                frequency=found.frequency,
                amount_class=found.amount_class,
                amount=found.amount,
                next_expected=found.next_expected,
                category_id=tag.category_id if tag else None,
                account_id=latest_fund.ledger_account_id if latest_fund else None,
                evidence=[
                    {
                        "entry_id": str(o.entry_id),
                        "date": o.date.isoformat(),
                        "amount": str(o.amount),
                    }
                    for o in found.evidence
                ],
                signature=found.signature,
            )
        )
    return made


def as_json(p: RecurringProposal) -> dict[str, Any]:
    return {
        "id": str(p.id),
        "name": p.name,
        "frequency": p.frequency,
        "amount_class": p.amount_class,
        "amount": Money(p.amount, "INR").as_string(),
        "next_expected": p.next_expected.isoformat(),
        "evidence": p.evidence,
        "state": p.state,
        "category_id": str(p.category_id) if p.category_id else None,
    }


def list_proposals(state: str = "proposed") -> list[RecurringProposal]:
    return list(RecurringProposal.objects.filter(state=state).order_by("-created_at"))


def get(proposal_id: uuid.UUID) -> RecurringProposal:
    p = RecurringProposal.objects.filter(id=proposal_id).first()
    if p is None:
        raise NotVisible("No such proposal.")
    return p  # type: ignore[no-any-return]


@transaction.atomic
def accept(actor: Actor, proposal: RecurringProposal, audit: AuditActor) -> RecurringProposal:
    if proposal.state != "proposed":
        raise Conflict(f"This proposal is already {proposal.state}.")
    if proposal.account_id is None:
        raise Conflict("This payment has no funding account to repeat from.")
    request = ledger_recurring.RecurringRequest(
        name=proposal.name,
        kind="expense",
        currency="INR",
        frequency=FREQUENCY[proposal.frequency],
        start_date=proposal.next_expected,
        amount=Money(proposal.amount, "INR") if proposal.amount_class == "fixed" else None,
        from_account_id=proposal.account_id,
        category_id=proposal.category_id,
    )
    item = ledger_recurring.create(request, actor, audit)
    ledger_recurring.link_past_occurrences(
        item, [uuid.UUID(e["entry_id"]) for e in proposal.evidence], audit
    )
    proposal.state = "accepted"
    proposal.recurring_item_id = item.id
    proposal.save()
    record_audit(
        audit, "accept", "recurring_proposal", proposal.id, after={"item_id": str(item.id)}
    )
    return proposal


@transaction.atomic
def dismiss(proposal: RecurringProposal, audit: AuditActor) -> RecurringProposal:
    if proposal.state != "proposed":
        raise Conflict(f"This proposal is already {proposal.state}.")
    proposal.state = "dismissed"
    proposal.save()
    record_audit(audit, "dismiss", "recurring_proposal", proposal.id)
    return proposal
