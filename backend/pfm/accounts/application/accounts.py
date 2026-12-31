"""Account queries and changes: list, detail, update, opening balance, duplicates (T036-T039)."""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Sequence
from typing import Any

from django.db import transaction

from pfm.accounts.application import balances, holdings
from pfm.accounts.application import events as account_events
from pfm.accounts.application.errors import OwnerOnly
from pfm.accounts.domain.numbers import InvalidAccountNumber, normalise_number
from pfm.accounts.infrastructure import crypto, repositories
from pfm.accounts.infrastructure.models import FinancialAccount
from pfm.audit.application.services import AuditActor, record_audit
from pfm.common import events
from pfm.common.close_blockers import blocking_reasons
from pfm.common.money import Money
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import Actor, current_tenant
from pfm.ledger.application import accounts_port, opening
from pfm.ledger.application.posting import PostingContext
from pfm.ledger.application.visibility import get_visibility

DEFAULT_STATES = ["open", "active", "dormant"]


def _visible(actor: Actor, queryset: Any) -> Any:
    visible = get_visibility().visible_ids(actor)
    return queryset if visible is None else queryset.filter(ledger_account_id__in=visible)


def get_account(actor: Actor, account_id: uuid.UUID) -> FinancialAccount:
    account = _visible(actor, repositories.accounts()).filter(id=account_id).first()
    if account is None:
        raise NotVisible("No such account.")
    account_checked: FinancialAccount = account
    return account_checked


def list_visible_account_ids(actor: Actor) -> list[uuid.UUID]:
    """Ids of the financial accounts this person may see."""
    return list(_visible(actor, repositories.accounts()).values_list("id", flat=True))


def institution_json(account: FinancialAccount) -> dict[str, Any] | None:
    if account.institution is not None:
        i = account.institution
        return {
            "code": i.code,
            "custom_institution_id": None,
            "name": i.name,
            "short_name": i.short_name,
            "kind": i.kind,
        }
    if account.custom_institution is not None:
        c = account.custom_institution
        return {
            "code": None,
            "custom_institution_id": str(c.id),
            "name": c.name,
            "short_name": None,
            "kind": "custom",
        }
    return None


def account_json(
    account: FinancialAccount,
    figures: balances.Figures,
    versions: Sequence[Any],
    day: dt.date,
    names: dict[uuid.UUID, str],
    warnings: Sequence[dict[str, str]] = (),
    checked: dt.date | None = None,
) -> dict[str, Any]:
    valid = [v for v in versions if v.effective_from <= day]
    current = max(valid, key=lambda v: v.effective_from) if valid else None
    card = (
        getattr(account, "card", None)
        if account.type == FinancialAccount.Type.CREDIT_CARD
        else None
    )
    return {
        "id": str(account.id),
        "nickname": account.nickname,
        "type": account.type,
        "last4": account.last4,
        **balances.figures_json(figures),
        "currency": account.currency,
        "institution": institution_json(account),
        "state": account.state,
        "open_date": account.open_date.isoformat(),
        "close_date": account.close_date.isoformat() if account.close_date else None,
        "successor_id": str(account.successor_id) if account.successor_id else None,
        "predecessor_ids": [str(p.id) for p in account.predecessors.all()],
        "ledger_account_id": str(account.ledger_account_id),
        "has_full_number": account.number_ciphertext is not None,
        "opening_balance_known": account.opening_balance_known,
        "statements_expected": account.statements_expected,
        "checked_to": checked.isoformat() if checked else None,
        "credit_limit": balances.money_json(Money(card.credit_limit, account.currency))
        if card
        else None,
        "current_holders": holdings.version_view(current, names) if current else None,
        "notes": account.notes or None,
        "warnings": list(warnings),
    }


def list_accounts(
    actor: Actor,
    *,
    as_of: dt.date | None,
    basis: str,
    type_: str | None = None,
    states: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Accounts the caller may see, with balances and "my" figures, and INR totals."""
    day = as_of or holdings.today()
    qs = _visible(actor, repositories.accounts()).filter(state__in=list(states or DEFAULT_STATES))
    if type_:
        qs = qs.filter(type=type_)
    rows = list(qs.order_by("type", "nickname"))
    names = holdings.person_names()
    ledger_balances = balances.balances_for(rows, day)
    versions = repositories.versions_for_accounts([a.id for a in rows])
    checked = repositories.checked_to([a.id for a in rows])
    results, pairs = [], []
    for account in rows:
        shares = holdings.shares_for_versions(versions.get(account.id, []), day)
        figures = balances.compute(
            account,
            ledger_balances[account.ledger_account_id],
            shares,
            actor.person_id,
            basis,
            day,
            names,
        )
        results.append(
            account_json(
                account,
                figures,
                versions.get(account.id, []),
                day,
                names,
                checked=checked.get(account.id),
            )
        )
        pairs.append((account, figures))
    return {"next_cursor": None, "results": results, "totals": balances.totals(pairs)}


def account_detail(
    actor: Actor,
    account: FinancialAccount,
    *,
    as_of: dt.date | None,
    basis: str,
    warnings: Sequence[dict[str, str]] = (),
) -> dict[str, Any]:
    day = as_of or holdings.today()
    names = holdings.person_names()
    versions = repositories.versions(account.id)
    shares = holdings.shares_for_versions(versions, day)
    balance = balances.balances_for([account], day)[account.ledger_account_id]
    figures = balances.compute(account, balance, shares, actor.person_id, basis, day, names)
    checked = repositories.checked_to([account.id]).get(account.id)
    return account_json(account, figures, versions, day, names, warnings, checked)


def balance_view(
    actor: Actor, account: FinancialAccount, *, as_of: dt.date | None, basis: str
) -> dict[str, Any]:
    day = as_of or holdings.today()
    names = holdings.person_names()
    shares = holdings.shares_for(account.id, day)
    balance = balances.balances_for([account], day)[account.ledger_account_id]
    figures = balances.compute(account, balance, shares, actor.person_id, basis, day, names)
    return {
        **balances.figures_json(figures),
        "as_of": day.isoformat(),
        "entries_url": (
            f"/api/v1/entries?account_id={account.ledger_account_id}&to={day.isoformat()}"
        ),
        "allocation": figures.allocation,
    }


def transactions_view(
    actor: Actor,
    account: FinancialAccount,
    *,
    date_from: dt.date | None,
    date_to: dt.date | None,
    search: str | None,
    oldest_first: bool,
    offset: int,
    limit: int,
) -> dict[str, Any]:
    """The account's posted lines, each with the balance after it (as of today, like the account's
    own balance, so the newest row equals it). While the opening balance is unknown the running
    balance is `null`: the page shows Unknown rather than a number that would be wrong."""
    rows, more, views = accounts_port.register(
        actor,
        account.ledger_account_id,
        as_of=holdings.today(),
        date_from=date_from,
        date_to=date_to,
        search=search,
        oldest_first=oldest_first,
        offset=offset,
        limit=limit,
    )
    by_entry = {view["id"]: view for view in views}
    known = account.opening_balance_known
    return {
        "next": str(offset + limit) if more else None,
        "balance_known": known,
        "results": [
            {
                "line_id": str(row.line_id),
                "side": row.side,
                "amount": balances.money_json(row.amount),
                "balance_after": balances.money_json(row.balance_after) if known else None,
                "entry": by_entry[str(row.entry.id)],
            }
            for row in rows
        ],
    }


# ------------------------------------------------------------------ changes
def _require_owner(actor: Actor) -> None:
    if not actor.is_owner:
        raise OwnerOnly("Ask the household owner to change this account.")


@transaction.atomic
def update_account(
    actor: Actor, audit: AuditActor, account: FinancialAccount, changes: dict[str, Any]
) -> FinancialAccount:
    """Change nickname, notes, statements_expected, the card limit, or the account number."""
    _require_owner(actor)
    plain: dict[str, Any] = {}
    before: dict[str, Any] = {}
    if "nickname" in changes:
        nickname = str(changes["nickname"]).strip()
        if not nickname:
            raise Problem("Give the account a nickname, like 'HDFC Savings'.")
        if repositories.nickname_taken(nickname, account.id):
            raise Conflict(
                f"You already have an account called {nickname}. Choose a different nickname."
            )
        before["nickname"], plain["nickname"] = account.nickname, nickname
        account.nickname = nickname
        accounts_port.rename_account(account.ledger_account_id, nickname)
    if "notes" in changes:
        before["notes"], plain["notes"] = account.notes, changes["notes"] or ""
        account.notes = changes["notes"] or ""
    if "statements_expected" in changes:
        before["statements_expected"] = account.statements_expected
        plain["statements_expected"] = bool(changes["statements_expected"])
        account.statements_expected = bool(changes["statements_expected"])
    account.save()
    if plain:
        record_audit(audit, "update", "financial_account", account.id, before=before, after=plain)
    if "credit_limit" in changes:
        _set_credit_limit(audit, account, changes["credit_limit"])
    if "account_number" in changes:
        _set_number(audit, account, changes["account_number"])
    fresh = repositories.account_by_id(account.id)  # the card row may have changed
    assert fresh is not None
    return fresh


def _set_credit_limit(audit: AuditActor, account: FinancialAccount, limit: Money) -> None:
    card = repositories.card_details(account.id)
    if card is None:
        raise Problem("Only a credit card has a credit limit.")
    if limit.currency != account.currency or limit.amount < 0:
        raise Problem("The credit limit must be zero or more, in the card's currency.")
    before = str(card.credit_limit)
    card.credit_limit = limit.amount
    card.save()
    record_audit(
        audit,
        "card_limit_change",
        "financial_account",
        account.id,
        before={"credit_limit": before},
        after={"credit_limit": str(limit.amount)},
    )
    events.publish(account_events.CardLimitEdited(current_tenant().id, account.id, limit.amount))


def _set_number(audit: AuditActor, account: FinancialAccount, number: str | None) -> None:
    """Set, replace or clear the full number. Only the last four digits are ever recorded."""
    had = account.number_ciphertext is not None
    if number is None:
        account.number_ciphertext = account.number_index = account.key_version = None
    else:
        try:
            normal = normalise_number(number)
        except InvalidAccountNumber as exc:
            raise Problem(str(exc)) from exc
        keyring = crypto.load_keyring()
        protected = crypto.protect_number(keyring, current_tenant().id, account.id, normal)
        account.number_ciphertext = protected.ciphertext
        account.number_index = protected.index
        account.key_version = protected.key_version
        account.last4 = protected.last4
    account.save()
    record_audit(
        audit,
        "number_change",
        "financial_account",
        account.id,
        before={"number_set": had},
        after={"number_set": number is not None, "last4": account.last4},
    )


@transaction.atomic
def set_opening_balance(
    actor: Actor,
    audit: AuditActor,
    ctx: PostingContext,
    account: FinancialAccount,
    *,
    amount: Money | None,
    date: dt.date | None,
    unknown: bool,
) -> FinancialAccount:
    """Post the opening balance, or leave it Unknown. It can only be set once."""
    _require_owner(actor)
    if unknown:
        return account
    assert amount is not None and date is not None
    if account.opening_balance_known:
        raise Conflict("This account already has its opening balance. Correct that entry instead.")
    if amount.currency != account.currency:
        raise Problem(f"The opening balance must be in {account.currency}, the account's currency.")
    if amount.amount > 0:
        opening.set_opening_balance(account.ledger_account_id, date, amount, actor, ctx)
    account.opening_balance_known = True
    account.save()
    record_audit(
        audit,
        "opening_balance",
        "financial_account",
        account.id,
        after={"date": date.isoformat(), "amount": amount.as_string()},
    )
    return account


def duplicate_check(
    *,
    type_: str,
    institution_code: str | None,
    custom_institution_id: uuid.UUID | None,
    account_number: str | None,
    last4: str | None,
) -> list[dict[str, Any]]:
    index = None
    if account_number:
        try:
            normal = normalise_number(account_number)
        except InvalidAccountNumber as exc:
            raise Problem(str(exc)) from exc
        index = crypto.blind_index(crypto.load_keyring(), normal)
        last4 = normal[-4:]
    found = repositories.possible_duplicates(
        type=type_,
        institution_code=institution_code,
        custom_institution_id=custom_institution_id,
        number_index=index,
        last4=last4,
    )
    return [
        {"id": str(a.id), "nickname": a.nickname, "type": a.type, "last4": a.last4} for a in found
    ]


@transaction.atomic
def close_account(
    actor: Actor, audit: AuditActor, account: FinancialAccount, on: dt.date
) -> FinancialAccount:
    """Close an account. Another module can keep it open (a card with an active EMI plan): every
    reason is returned to the owner and nothing changes."""
    _require_owner(actor)
    if account.state == FinancialAccount.State.CLOSED:
        raise Conflict("This account is already closed.")
    reasons = blocking_reasons(account.id)
    if reasons:
        raise Conflict("This account can't be closed yet: " + "; ".join(reasons) + ".")
    account.state = FinancialAccount.State.CLOSED
    account.close_date = on
    account.save()
    accounts_port.close_account(account.ledger_account_id)
    record_audit(audit, "close", "financial_account", account.id, after={"close_date": str(on)})
    events.publish(account_events.AccountClosed(current_tenant().id, account.id, on))
    return account
