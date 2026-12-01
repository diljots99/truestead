"""Opening balances: the balance an account already has when tracking starts (FR-023, T068)."""

from __future__ import annotations

import datetime as dt
import uuid

from django.db import transaction

from pfm.common.money import Money
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import Actor
from pfm.ledger.application import posting
from pfm.ledger.application.posting import PostingContext
from pfm.ledger.application.visibility import can_see
from pfm.ledger.domain.entries import EntryDraft
from pfm.ledger.domain.templates import AccountRef, get_template
from pfm.ledger.infrastructure import repositories
from pfm.ledger.infrastructure.models import JournalEntry, LedgerAccount


class WrongOpeningAccount(Problem):
    code = "wrong_account"
    title = "An opening balance can't be set here"


def has_opening_balance(account_id: uuid.UUID) -> bool:
    """True when a posted opening balance exists that has not been reversed."""
    return (
        JournalEntry.objects.filter(
            kind=JournalEntry.Kind.OPENING_BALANCE,
            state=JournalEntry.State.POSTED,
            lines__ledger_account_id=account_id,
            reversed_by__isnull=True,
        )
        .exclude(reverses_entry__isnull=False)
        .exists()
    )


@transaction.atomic
def set_opening_balance(
    account_id: uuid.UUID, as_of: dt.date, amount: Money, actor: Actor, ctx: PostingContext
) -> JournalEntry:
    """Post the opening balance. For a card or loan the amount is what is owed."""
    if not actor.is_owner:
        raise NotVisible("Ask the household owner to set opening balances.")
    account: LedgerAccount | None = LedgerAccount.objects.filter(id=account_id).first()
    if account is None or not can_see(actor, account.id):
        raise NotVisible("No such account.")
    if account.type not in (LedgerAccount.Type.ASSET, LedgerAccount.Type.LIABILITY):
        raise WrongOpeningAccount(
            "Only accounts that hold money, or owe it, have opening balances."
        )
    if account.state != LedgerAccount.State.ACTIVE:
        raise WrongOpeningAccount(f"{account.name} is closed. Reopen it first.")
    if amount.currency != account.currency:
        raise WrongOpeningAccount(f"{account.name} uses {account.currency}.")
    if not amount.is_positive():
        raise Problem("An opening balance must be above zero. Leave it out if the balance is nil.")
    if has_opening_balance(account.id):
        raise Conflict(
            f"{account.name} already has an opening balance. Correct that entry instead of "
            "adding a second one."
        )
    equity = repositories.system_account("SYS-OPENING-EQUITY")
    lines = get_template("opening_balance")(
        amount=amount,
        account=AccountRef(account.id, account.currency, account.type),
        equity=AccountRef(equity.id, equity.currency, equity.type),
    )
    draft = EntryDraft(as_of, f"Opening balance for {account.name}", "opening_balance", lines)
    return posting.post(draft, ctx)
