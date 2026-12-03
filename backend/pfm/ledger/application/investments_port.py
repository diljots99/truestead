"""The ledger's public port for the investments module (F06 contracts/ingestion-port.md section 2).

Investments builds no journal entries itself: it names a template and the accounts, and the ledger
posts the balanced lines. Accounts are given as ledger account ids or system codes (`SYS-...`).
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from pfm.audit.application.services import AuditActor
from pfm.common.money import Money
from pfm.identity.application.membership import Actor
from pfm.ledger.application import accounts_port, corrections, posting
from pfm.ledger.application.accounts_port import create_backing_account
from pfm.ledger.application.posting import PostingContext
from pfm.ledger.domain.entries import EntryDraft
from pfm.ledger.domain.templates import AccountRef, get_template
from pfm.ledger.infrastructure import repositories
from pfm.ledger.infrastructure.models import Category, JournalEntry, JournalLine

ENTRY_KIND = {
    "investment_income": JournalEntry.Kind.INCOME,
    "investment_opening": JournalEntry.Kind.OPENING_BALANCE,
}
ACCOUNT_ARGS = (
    "holding",
    "transit",
    "gain_account",
    "tds_account",
    "income_account",
    "old_holding",
    "new_holding",
    "source",
    "destination",
    "equity",
)

__all__ = ["create_backing_account", "derived_context", "post_event", "reverse_entry"]


def _ref(account: uuid.UUID | str) -> AccountRef:
    row = (
        repositories.system_account(account)
        if isinstance(account, str)
        else repositories.get_account(account)
    )
    return AccountRef(row.id, row.currency, row.type)


def derived_context(audit: AuditActor, reason: str) -> PostingContext:
    return accounts_port.derived_context(audit, reason)


def category_id(template_ref: str) -> uuid.UUID | None:
    """The household's category copied from a template node, by template reference."""
    found: uuid.UUID | None = (
        Category.objects.filter(template_ref=template_ref, active=True)
        .values_list("id", flat=True)
        .first()
    )
    return found


def post_event(
    template_name: str,
    *,
    on: dt.date,
    description: str,
    ctx: PostingContext,
    **named: Any,
) -> uuid.UUID:
    """Post one investment event. Account arguments are ids or system codes; amounts are Money."""
    args = {k: (_ref(v) if k in ACCOUNT_ARGS else v) for k, v in named.items()}
    lines = get_template(template_name)(**args)
    kind = ENTRY_KIND.get(template_name, JournalEntry.Kind.JOURNAL)
    entry = posting.post(EntryDraft(on, description, kind, lines), ctx)
    return entry.id


def reverse_entry(actor: Actor, entry_id: uuid.UUID, reason: str, ctx: PostingContext) -> uuid.UUID:
    """Reverse a posted investment entry (a reversing entry; the original stays)."""
    entry = JournalEntry.objects.get(id=entry_id)
    return corrections.correct(entry, reason, None, actor, ctx).reversal.id


def entry_amount(entry_id: uuid.UUID) -> Money | None:
    """The debit total of an entry, for tests and the cash-leg screen."""
    rows = list(JournalLine.objects.filter(entry_id=entry_id, side="D"))
    if not rows:
        return None
    return Money(sum((r.amount for r in rows), 0), rows[0].currency)


def visible_ledger_ids(actor: Actor) -> set[uuid.UUID] | None:
    """Ledger accounts the member can see (None: all). Holdings follow their backing account."""
    from pfm.ledger.application import visibility

    return visibility.get_visibility().visible_ids(actor)


def reclassify_to_invest_transit(
    actor: Actor, entry_id: uuid.UUID, line_no: int, reason: str, ctx: PostingContext
) -> uuid.UUID:
    """Move a bank line's other side onto Investment cash in transit (a linked, Derived entry)."""
    from pfm.ledger.application import reclassification

    entry = JournalEntry.objects.get(id=entry_id)
    transit = repositories.system_account("SYS-INVEST-TRANSIT")
    return reclassification.reclassify(entry, line_no, transit.id, reason, actor, ctx).id


def entry_account_balance(ledger_account_id: uuid.UUID, as_of: dt.date | None) -> Money:
    return accounts_port.balances([ledger_account_id], as_of)[ledger_account_id]


def transit_balance(as_of: dt.date | None = None) -> Money:
    return entry_account_balance(repositories.system_account("SYS-INVEST-TRANSIT").id, as_of)


def context(
    audit: AuditActor,
    reason: str,
    *,
    status: str = "Inferred",
    from_document: bool = False,
    relocate_locked: bool = False,
) -> PostingContext:
    """A posting context for an investment entry: owner-entered (Inferred) or read from a
    statement (Verified), with the reason shown in the entry's status history."""
    return PostingContext(
        actor=audit,
        source_type=(
            JournalEntry.SourceType.DOCUMENT
            if from_document
            else JournalEntry.SourceType.OWNER_ENTRY
        ),
        status=status,
        status_reason=reason,
        relocate_locked=relocate_locked,
    )


def close_account_if_empty(ledger_account_id: uuid.UUID) -> None:
    accounts_port.close_account(ledger_account_id)
