"""TransactionService: plain-language events turned into balanced entries (FR-005, T045).

US1 covers income and expense. Transfer, card payment, loan payment and split arrive with US3/US4.
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass

from django.db import transaction

from pfm.common.money import Money
from pfm.common.problems import NotVisible, Problem
from pfm.identity.application.membership import Actor
from pfm.ledger.application import categories, posting
from pfm.ledger.application.posting import PostingContext
from pfm.ledger.application.visibility import can_use
from pfm.ledger.domain.entries import EntryDraft
from pfm.ledger.domain.templates import AccountRef, get_template
from pfm.ledger.infrastructure import repositories
from pfm.ledger.infrastructure.models import CategoryTag, JournalEntry, JournalLine, LedgerAccount

SUPPORTED = {"income", "expense"}


class UnsupportedKind(Problem):
    code = "unsupported_kind"
    title = "This kind of transaction isn't available yet"


class WrongAccount(Problem):
    code = "wrong_account"
    title = "That account can't be used here"


@dataclass(frozen=True)
class TransactionRequest:
    kind: str
    date: dt.date
    description: str
    amount: Money
    from_account_id: uuid.UUID | None = None
    to_account_id: uuid.UUID | None = None
    category_id: uuid.UUID | None = None
    post: bool = True


def _account(actor: Actor, account_id: uuid.UUID | None, role: str) -> LedgerAccount:
    if account_id is None:
        raise WrongAccount(f"Choose the account the money {role}.")
    account: LedgerAccount | None = LedgerAccount.objects.filter(id=account_id).first()
    if account is None or not can_use(actor, account.id, account.is_system):
        raise NotVisible("No such account.")
    if account.state != LedgerAccount.State.ACTIVE:
        raise WrongAccount(f"{account.name} is closed. Reopen it or choose another account.")
    return account


def _optional(
    actor: Actor, account_id: uuid.UUID | None, default_code: str, role: str
) -> LedgerAccount:
    if account_id is None:
        return repositories.system_account(default_code)
    return _account(actor, account_id, role)


def ref(account: LedgerAccount) -> AccountRef:
    return AccountRef(account.id, account.currency, account.type)


@transaction.atomic
def record(request: TransactionRequest, actor: Actor, ctx: PostingContext) -> JournalEntry:
    """Record income or expense, posted (default) or as a draft, with an optional category."""
    if request.kind not in SUPPORTED:
        raise UnsupportedKind(
            f"Recording a {request.kind.replace('_', ' ')} comes in a later release."
        )
    category = categories.get_category(request.category_id) if request.category_id else None
    if request.kind == "expense":
        paid_from = _account(actor, request.from_account_id, "left from")
        expense_account = _optional(
            actor, request.to_account_id, "SYS-HOUSEHOLD-EXPENSES", "was spent on"
        )
        if category is not None:
            categories.check_fits(category, expense_account.type)
        try:
            lines = get_template("expense")(
                amount=request.amount,
                expense_account=ref(expense_account),
                paid_from=ref(paid_from),
                category_id=category.id if category else None,
            )
        except ValueError as exc:
            raise WrongAccount(str(exc)) from exc
    else:
        received_into = _account(actor, request.to_account_id, "arrived in")
        income_account = _optional(
            actor, request.from_account_id, "SYS-HOUSEHOLD-INCOME", "came from"
        )
        if category is not None:
            categories.check_fits(category, income_account.type)
        try:
            lines = get_template("income")(
                amount=request.amount,
                income_account=ref(income_account),
                received_into=ref(received_into),
                category_id=category.id if category else None,
            )
        except ValueError as exc:
            raise WrongAccount(str(exc)) from exc
    draft = EntryDraft(request.date, request.description, request.kind, lines)
    entry = posting.post(draft, ctx) if request.post else posting.save_draft(draft, ctx)
    if category is not None:
        source = CategoryTag.Source.OWNER if actor.is_owner else CategoryTag.Source.MEMBER
        for line in JournalLine.objects.filter(entry=entry).select_related("ledger_account"):
            if line.ledger_account.type in categories.CATEGORY_KINDS:
                categories.tag_line(line, category, source=source, actor=ctx.actor)
    return entry
