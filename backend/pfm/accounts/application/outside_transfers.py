"""OutsideTransferService: money sent to, or received from, an account that isn't tracked (R8).

These are never proposed as transfers (FR-026). The owner says what each was, and the
Transfer-in-transit side is moved by an F01 reclassification: nothing is edited and the choice is
audited. A later loan repayment is an ordinary entry against the same receivable or payable.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from pfm.accounts.application import candidates, upi_ids
from pfm.accounts.application.errors import OwnerOnly
from pfm.accounts.application.transfers import _visible_accounts
from pfm.accounts.infrastructure import repositories
from pfm.accounts.infrastructure.models import TransferProposal
from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application import membership
from pfm.identity.application.membership import Actor
from pfm.ledger.application import accounts_port

SENT = {
    "gift_given": "SYS-HOUSEHOLD-EXPENSES",
    "expense": "SYS-HOUSEHOLD-EXPENSES",
    "loan_given": "SYS-RECEIVABLES",
}
RECEIVED = {
    "gift_received": "SYS-HOUSEHOLD-INCOME",
    "income": "SYS-HOUSEHOLD-INCOME",
    "loan_received": "SYS-PAYABLES",
}
NEEDS_CATEGORY = {"gift_given", "expense", "gift_received", "income"}
NEEDS_PERSON = {"loan_given", "loan_received"}
CHOICES = {**SENT, **RECEIVED}


class OpenProposalExists(Conflict):
    code = "open_proposal_exists"
    title = "This entry has an open proposal"


class AlreadyClassified(Conflict):
    code = "already_classified"
    title = "This entry was already classified"


@dataclass(frozen=True)
class Classification:
    choice: str
    category_id: uuid.UUID | None = None
    person_id: uuid.UUID | None = None
    memo: str = ""


def _open_proposal_lines() -> set[uuid.UUID]:
    rows = TransferProposal.objects.filter(state=TransferProposal.State.OPEN)
    return {
        line
        for out, inn in rows.values_list("outflow_line_id", "inflow_line_id")
        for line in (out, inn)
    }


def _one_sided(actor: Actor) -> list[accounts_port.TransferCandidate]:
    accounts = repositories.accounts()
    seen = _visible_accounts(actor)
    if seen is not None:
        accounts = accounts.filter(id__in=seen)
    return accounts_port.one_sided_transfers([a.ledger_account_id for a in accounts])


def list_outside(actor: Actor) -> list[dict[str, Any]]:
    """One-sided transfers on tracked accounts with no open proposal and no link."""
    waiting = _open_proposal_lines()
    found = [c for c in _one_sided(actor) if c.line.line_id not in waiting]
    tracked = repositories.accounts_by_ledger_ids({c.line.ledger_account_id for c in found})
    stored = accounts_port.references_for({c.line.entry_id for c in found})  # one query, not N
    own = upi_ids.own_account_map()  # one query
    named = {a.id: a for a in repositories.accounts().filter(id__in=set(own.values()))}
    results = []
    for c in found:
        account = tracked[c.line.ledger_account_id]
        loaded = candidates.Loaded(
            candidate=_stub(c, account),
            source=c,
            account=account,
            references=tuple(v for _k, v in stored.get(c.line.entry_id, [])),
        )
        row = candidates.side_json(loaded)
        # a UPI id of another of the owner's accounts in the narration: where it likely went
        hint = next(
            (
                named[a]
                for a in sorted(upi_ids.own_upi_accounts(c.line.description, own))
                if a != account.id and a in named
            ),
            None,
        )
        row["own_upi_account"] = (
            {"id": str(hint.id), "nickname": hint.nickname} if hint is not None else None
        )
        results.append(row)
    return results


def _stub(c: accounts_port.TransferCandidate, account: Any) -> Any:
    from pfm.accounts.domain import matching as m

    return m.Candidate(
        c.line.line_id,
        c.line.entry_id,
        account.id,
        c.line.entry_date,
        c.line.amount,
        frozenset(),
        c.line.description,
    )


def classify(
    actor: Actor, audit: AuditActor, entry_id: uuid.UUID, choice: Classification
) -> list[uuid.UUID]:
    if not actor.is_owner:
        raise OwnerOnly("Ask the household owner to classify these.")
    if choice.choice not in CHOICES:
        raise Problem("Choose gift or expense, loan, or income.")
    if choice.choice in NEEDS_CATEGORY and choice.category_id is None:
        problem = Problem("Choose a category for this.")
        problem.code = "category_required"
        raise problem
    if choice.choice in NEEDS_PERSON and (
        choice.person_id is None or membership.active_person_name(choice.person_id) is None
    ):
        problem = Problem("Say who the loan is with.")
        problem.code = "person_required"
        raise problem
    found = next((c for c in _one_sided(actor) if c.line.entry_id == entry_id), None)
    if found is None:
        if accounts_port.already_classified(entry_id):
            raise AlreadyClassified("This entry was already classified.")
        raise NotVisible("No such transfer waiting for a choice.")
    if found.line.line_id in _open_proposal_lines():
        raise OpenProposalExists(
            "This looks like one side of a transfer between your own accounts. Confirm or "
            "dismiss that proposal first."
        )
    sent = found.is_outflow
    if (choice.choice in SENT) != sent:
        problem = Problem(
            "This money left your account, so it can't be marked as received."
            if sent
            else "This money arrived in your account, so it can't be marked as given."
        )
        problem.code = "direction_mismatch"
        raise problem
    reclass_id = accounts_port.classify_outside_transfer(
        actor,
        entry_id,
        to_account_code=CHOICES[choice.choice],
        category_id=choice.category_id if choice.choice in NEEDS_CATEGORY else None,
        person_id=choice.person_id if choice.choice in NEEDS_PERSON else None,
        reason=f"Classified as {choice.choice.replace('_', ' ')}"
        + (f": {choice.memo}" if choice.memo else ""),
        ctx=accounts_port.derived_context(audit, "outside transfer classified"),
    )
    record_audit(
        audit,
        "classify",
        "journal_entry",
        entry_id,
        after={
            "choice": choice.choice,
            "category_id": str(choice.category_id) if choice.category_id else None,
            "person_id": str(choice.person_id) if choice.person_id else None,
            "reclassification_entry_id": str(reclass_id),
        },
    )
    return [reclass_id]
