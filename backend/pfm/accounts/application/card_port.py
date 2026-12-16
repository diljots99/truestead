"""What the cards module (F19) may read about a credit-card account (module-ports.md).

It returns plain DTOs, never this module's models, so cards never imports accounts' tables.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from pfm.accounts.application import accounts, holdings
from pfm.accounts.infrastructure import repositories
from pfm.accounts.infrastructure.models import FinancialAccount
from pfm.common.problems import NotVisible
from pfm.common.shares import Share
from pfm.identity.application.membership import Actor
from pfm.ledger.application import accounts_port


@dataclass(frozen=True)
class Holder:
    person_id: uuid.UUID
    legal_pct: Decimal
    responsibility_pct: Decimal


@dataclass(frozen=True)
class CardAccount:
    id: uuid.UUID
    nickname: str
    last4: str | None
    currency: str
    state: str
    ledger_account_id: uuid.UUID
    network: str | None
    open_date: dt.date
    credit_limit_at_registration: Decimal | None
    close_date: dt.date | None = None
    opening_balance_known: bool = True


def _dto(account: FinancialAccount) -> CardAccount:
    card = getattr(account, "card", None)
    return CardAccount(
        id=account.id,
        nickname=account.nickname,
        last4=account.last4,
        currency=account.currency,
        state=account.state,
        ledger_account_id=account.ledger_account_id,
        network=card.network if card else None,
        open_date=account.open_date,
        credit_limit_at_registration=card.credit_limit if card else None,
        close_date=account.close_date,
        opening_balance_known=account.opening_balance_known,
    )


def get_card(actor: Actor, account_id: uuid.UUID) -> CardAccount:
    """A credit card this person may see."""
    account = accounts.get_account(actor, account_id)
    if account.type != FinancialAccount.Type.CREDIT_CARD:
        raise NotVisible("No such credit card.")
    return _dto(account)


def list_cards(actor: Actor, include_closed: bool = False) -> list[CardAccount]:
    visible = set(accounts.list_visible_account_ids(actor))
    rows = repositories.accounts().filter(type=FinancialAccount.Type.CREDIT_CARD, id__in=visible)
    if not include_closed:
        rows = rows.exclude(state__in=["closed", "replaced"])
    return [_dto(a) for a in rows.order_by("nickname")]


def system_card(account_id: uuid.UUID) -> CardAccount | None:
    """A card by id for the system (events, the ingestion hook), regardless of who is asking."""
    account = repositories.account_by_id(account_id)
    if account is None or account.type != FinancialAccount.Type.CREDIT_CARD:
        return None
    return _dto(account)


def every_card() -> list[CardAccount]:
    """Every card account, closed and replaced ones too: a past date still owes what it owed."""
    rows = repositories.accounts().filter(type=FinancialAccount.Type.CREDIT_CARD)
    return [_dto(a) for a in rows.order_by("nickname", "id")]


def shares_over(
    account_ids: Sequence[uuid.UUID], days: Sequence[dt.date]
) -> dict[tuple[uuid.UUID, dt.date], tuple[Share, ...]]:
    return holdings.shares_over(account_ids, days)


def holders(account_id: uuid.UUID, day: dt.date) -> list[Holder]:
    """Holders and responsibility on a date (FR-025)."""
    return [
        Holder(s.person_id, s.legal_pct, s.responsibility_pct)
        for s in holdings.shares_for(account_id, day)
    ]


def set_viewers(
    audit: object, account_id: uuid.UUID, person_ids: list[uuid.UUID], reason: str
) -> None:
    account = repositories.account_by_id(account_id)
    if account is None:
        raise NotVisible("No such account.")
    holdings.set_additional_viewers(audit, account, person_ids, reason)  # type: ignore[arg-type]


def person_name(person_id: uuid.UUID) -> str:
    return holdings.person_names().get(person_id, "")


def source_account_names(entry_ids: list[uuid.UUID]) -> dict[uuid.UUID, str]:
    """For each entry, the nickname of the financial account on its other side: the entry itself,
    or the entry it is linked to as a transfer (a card payment's bank account)."""
    counterpart = accounts_port.counterpart_entries(entry_ids)
    names = {a.ledger_account_id: a.nickname for a in repositories.accounts()}
    found = accounts_port.ledger_accounts_of_entries(
        [*entry_ids, *counterpart.values()], list(names)
    )
    return {
        entry: names[found[source]]
        for entry in entry_ids
        if (source := counterpart.get(entry, entry)) in found
    }
